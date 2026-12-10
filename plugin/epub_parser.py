"""Pure-Python EPUB parser and sentence-aware text chunker for TTS narration."""

from dataclasses import dataclass
from html.parser import HTMLParser
import os
import posixpath
import re
import urllib.parse
import zipfile
import xml.etree.ElementTree as ET


BOILERPLATE_TITLE_RE = re.compile(
    r'^\s*(cover|title\s*page|copyright|table\s*of\s*contents|contents|toc|'
    r'dedication|colophon|half\s*title|about\s*the\s*author|also\s*by|'
    r'acknowledg[e]?ments?|front\s*matter|back\s*matter|imprint|illustrations)\s*$',
    re.IGNORECASE,
)

BLOCK_TAGS = frozenset({
    'p', 'div', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6',
    'li', 'blockquote', 'section', 'article', 'tr', 'dt', 'dd',
})
SKIP_TAGS = frozenset({'script', 'style', 'nav', 'svg', 'head', 'noscript'})
HEADING_TAGS = frozenset({'h1', 'h2', 'h3', 'title'})


@dataclass
class Chapter:
    """Represents one spine item extracted from an EPUB."""

    index: int
    title: str
    href: str
    text: str
    char_count: int
    selected_by_default: bool


@dataclass
class EpubBook:
    """Parsed EPUB metadata, optional cover bytes, and ordered chapters."""

    title: str
    authors: list[str]
    language: str
    description: str
    cover_bytes: bytes | None
    cover_ext: str
    chapters: list[Chapter]


class _HTMLTextExtractor(HTMLParser):
    """Extracts clean readable text and candidate heading from XHTML."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self._chunks: list[str] = []
        self._skip_depth = 0
        self._in_heading: str | None = None
        self._heading_buf: list[str] = []
        self.headings: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs):
        tag_l = tag.lower()
        if tag_l in SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0:
            return
        if tag_l == 'br':
            self._chunks.append('\n')
        elif tag_l in BLOCK_TAGS:
            self._chunks.append('\n\n')
        if tag_l in HEADING_TAGS and self._in_heading is None:
            self._in_heading = tag_l
            self._heading_buf = []

    def handle_endtag(self, tag: str):
        tag_l = tag.lower()
        if tag_l in SKIP_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if tag_l == self._in_heading:
            heading_text = _normalize_inline(' '.join(self._heading_buf))
            if heading_text and tag_l not in self.headings:
                self.headings[tag_l] = heading_text
            self._in_heading = None
            self._heading_buf = []
        if self._skip_depth > 0:
            return
        if tag_l in BLOCK_TAGS:
            self._chunks.append('\n\n')

    def handle_data(self, data: str):
        if self._skip_depth > 0:
            if self._in_heading == 'title' and data:
                self._heading_buf.append(data)
            return
        if self._in_heading is not None:
            self._heading_buf.append(data)
        self._chunks.append(data)

    def get_text(self) -> str:
        raw = ''.join(self._chunks)
        lines = [_normalize_inline(line) for line in raw.splitlines()]
        # Collapse multiple blank lines into single paragraph separators.
        out: list[str] = []
        prev_blank = True
        for line in lines:
            if not line:
                if not prev_blank:
                    out.append('')
                prev_blank = True
            else:
                out.append(line)
                prev_blank = False
        return '\n\n'.join(part for part in '\n'.join(out).split('\n\n') if part.strip()).strip()

    def best_heading(self) -> str:
        for key in ('h1', 'h2', 'h3', 'title'):
            val = self.headings.get(key, '').strip()
            if val:
                return val
        return ''


def _normalize_inline(text: str) -> str:
    return re.sub(r'[ \t\r\f\v]+', ' ', text).strip()


def _strip_ns(tag: str) -> str:
    return tag.split('}', 1)[-1] if '}' in tag else tag


def _resolve_zip_path(base_dir: str, href: str) -> str:
    clean_href = urllib.parse.unquote(href.split('#', 1)[0].strip())
    if not clean_href:
        return ''
    if base_dir:
        joined = posixpath.join(base_dir, clean_href)
    else:
        joined = clean_href
    return posixpath.normpath(joined).lstrip('/')


def _find_opf_path(zf: zipfile.ZipFile) -> str:
    try:
        container_bytes = zf.read('META-INF/container.xml')
    except KeyError as exc:
        raise ValueError('Invalid EPUB: missing META-INF/container.xml') from exc
    root = ET.fromstring(container_bytes)
    for elem in root.iter():
        if _strip_ns(elem.tag) == 'rootfile':
            full_path = elem.attrib.get('full-path', '').strip()
            if full_path:
                return full_path
    raise ValueError('Invalid EPUB: no OPF rootfile declared in container.xml')


def _parse_nav_toc(zf: zipfile.ZipFile, nav_path: str) -> dict[str, str]:
    """Extracts href -> title mapping from an EPUB3 XHTML nav document."""
    titles: dict[str, str] = {}
    if nav_path not in zf.namelist():
        return titles
    nav_dir = posixpath.dirname(nav_path)
    try:
        raw = zf.read(nav_path).decode('utf-8', errors='replace')
        root = ET.fromstring(raw)
    except ET.ParseError:
        return titles

    for nav_elem in root.iter():
        if _strip_ns(nav_elem.tag) != 'nav':
            continue
        epub_type = ''
        for attr_k, attr_v in nav_elem.attrib.items():
            if _strip_ns(attr_k) == 'type':
                epub_type = attr_v
        if epub_type and 'toc' not in epub_type.split():
            continue
        for anchor in nav_elem.iter():
            if _strip_ns(anchor.tag) != 'a':
                continue
            href = anchor.attrib.get('href', '').strip()
            label = _normalize_inline(''.join(anchor.itertext()))
            resolved = _resolve_zip_path(nav_dir, href)
            if resolved and label and resolved not in titles:
                titles[resolved] = label
        if titles:
            break
    return titles


def _parse_ncx_toc(zf: zipfile.ZipFile, ncx_path: str) -> dict[str, str]:
    """Extracts href -> title mapping from an EPUB2 toc.ncx file."""
    titles: dict[str, str] = {}
    if ncx_path not in zf.namelist():
        return titles
    ncx_dir = posixpath.dirname(ncx_path)
    try:
        raw = zf.read(ncx_path).decode('utf-8', errors='replace')
        root = ET.fromstring(raw)
    except ET.ParseError:
        return titles

    for nav_point in root.iter():
        if _strip_ns(nav_point.tag) != 'navPoint':
            continue
        label = ''
        src = ''
        for child in nav_point:
            cname = _strip_ns(child.tag)
            if cname == 'navLabel':
                label = _normalize_inline(''.join(child.itertext()))
            elif cname == 'content':
                src = child.attrib.get('src', '').strip()
        resolved = _resolve_zip_path(ncx_dir, src)
        if resolved and label and resolved not in titles:
            titles[resolved] = label
    return titles


def _is_boilerplate(title: str, href: str, char_count: int, min_chars: int) -> bool:
    if char_count < min_chars:
        return True
    if BOILERPLATE_TITLE_RE.match(title or ''):
        return True
    stem = posixpath.splitext(posixpath.basename(href))[0]
    if BOILERPLATE_TITLE_RE.match(stem.replace('_', ' ').replace('-', ' ')):
        return True
    return False


def parse_epub(epub_path: str, min_chars: int = 80) -> EpubBook:
    """Parse an EPUB file into metadata, cover image bytes, and chapters."""
    if not os.path.isfile(epub_path):
        raise FileNotFoundError(f'EPUB file not found: {epub_path}')

    with zipfile.ZipFile(epub_path, 'r') as zf:
        opf_path = _find_opf_path(zf)
        opf_dir = posixpath.dirname(opf_path)
        opf_root = ET.fromstring(zf.read(opf_path))

        title = 'Untitled Book'
        authors: list[str] = []
        language = 'en'
        description = ''
        cover_id = ''

        manifest: dict[str, dict[str, str]] = {}
        spine_ids: list[str] = []
        spine_toc_id = ''

        for elem in opf_root:
            ename = _strip_ns(elem.tag)
            if ename == 'metadata':
                got_title = False
                for m in elem:
                    mname = _strip_ns(m.tag)
                    text = _normalize_inline(''.join(m.itertext()))
                    if mname == 'title' and text and not got_title:
                        title = text
                        got_title = True
                    elif mname == 'creator' and text:
                        authors.append(text)
                    elif mname == 'language' and text:
                        language = text
                    elif mname == 'description' and text and not description:
                        description = text
                    elif mname == 'meta' and m.attrib.get('name') == 'cover':
                        cover_id = m.attrib.get('content', '').strip()
            elif ename == 'manifest':
                for item in elem:
                    if _strip_ns(item.tag) != 'item':
                        continue
                    item_id = item.attrib.get('id', '').strip()
                    if not item_id:
                        continue
                    manifest[item_id] = {
                        'href': item.attrib.get('href', ''),
                        'media_type': item.attrib.get('media-type', ''),
                        'properties': item.attrib.get('properties', ''),
                    }
            elif ename == 'spine':
                spine_toc_id = elem.attrib.get('toc', '').strip()
                for itemref in elem:
                    if _strip_ns(itemref.tag) == 'itemref':
                        idref = itemref.attrib.get('idref', '').strip()
                        if idref:
                            spine_ids.append(idref)

        if not authors:
            authors = ['Unknown Author']

        # Resolve cover bytes.
        cover_bytes: bytes | None = None
        cover_ext = '.jpg'
        cover_item = None
        for item in manifest.values():
            if 'cover-image' in item.get('properties', '').split():
                cover_item = item
                break
        if cover_item is None and cover_id and cover_id in manifest:
            cover_item = manifest[cover_id]
        if cover_item is not None:
            cover_path = _resolve_zip_path(opf_dir, cover_item['href'])
            if cover_path in zf.namelist():
                cover_bytes = zf.read(cover_path)
                ext = posixpath.splitext(cover_path)[1].lower()
                if ext in ('.jpg', '.jpeg', '.png', '.webp'):
                    cover_ext = '.jpg' if ext == '.jpeg' else ext

        # Resolve TOC titles (EPUB3 nav takes priority, then EPUB2 NCX).
        toc_titles: dict[str, str] = {}
        nav_item = next(
            (it for it in manifest.values() if 'nav' in it.get('properties', '').split()),
            None,
        )
        if nav_item is not None:
            toc_titles.update(_parse_nav_toc(zf, _resolve_zip_path(opf_dir, nav_item['href'])))

        ncx_item = manifest.get(spine_toc_id) if spine_toc_id else None
        if ncx_item is None:
            ncx_item = next(
                (it for it in manifest.values() if it.get('media_type') == 'application/x-dtbncx+xml'),
                None,
            )
        if ncx_item is not None:
            ncx_titles = _parse_ncx_toc(zf, _resolve_zip_path(opf_dir, ncx_item['href']))
            for k, v in ncx_titles.items():
                toc_titles.setdefault(k, v)

        chapters: list[Chapter] = []
        zip_names = set(zf.namelist())
        for idx, idref in enumerate(spine_ids, start=1):
            item = manifest.get(idref)
            if item is None:
                continue
            media_type = item.get('media_type', '')
            if media_type and 'html' not in media_type and 'xml' not in media_type:
                continue
            if 'nav' in item.get('properties', '').split():
                continue

            full_href = _resolve_zip_path(opf_dir, item['href'])
            if full_href not in zip_names:
                continue

            html_raw = zf.read(full_href).decode('utf-8', errors='replace')
            parser = _HTMLTextExtractor()
            parser.feed(html_raw)
            parser.close()
            text = parser.get_text()
            if not text:
                continue

            chap_title = (
                toc_titles.get(full_href)
                or parser.best_heading()
                or f'Chapter {len(chapters) + 1}'
            )
            char_count = len(text)
            chapters.append(
                Chapter(
                    index=len(chapters),
                    title=chap_title,
                    href=full_href,
                    text=text,
                    char_count=char_count,
                    selected_by_default=not _is_boilerplate(chap_title, full_href, char_count, min_chars),
                )
            )

    return EpubBook(
        title=title,
        authors=authors,
        language=language,
        description=description,
        cover_bytes=cover_bytes,
        cover_ext=cover_ext,
        chapters=chapters,
    )


def _split_long_segment(segment: str, max_chars: int) -> list[str]:
    """Splits a single sentence or run-on text cleanly without breaking words."""
    words = segment.split()
    if not words:
        return []
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0
    for word in words:
        if len(word) > max_chars:
            if current:
                chunks.append(' '.join(current))
                current = []
                current_len = 0
            for pos in range(0, len(word), max_chars):
                chunks.append(word[pos:pos + max_chars])
            continue
        extra = len(word) if not current else len(word) + 1
        if current_len + extra > max_chars:
            chunks.append(' '.join(current))
            current = [word]
            current_len = len(word)
        else:
            current.append(word)
            current_len += extra
    if current:
        chunks.append(' '.join(current))
    return chunks


def split_text_chunks(text: str, max_chars: int = 1800) -> list[str]:
    """Split text into sentence- and paragraph-aware chunks <= max_chars."""
    if max_chars < 50:
        raise ValueError('max_chars must be at least 50')
    cleaned = (text or '').strip()
    if not cleaned:
        return []

    paragraphs = [p.strip() for p in re.split(r'\n\s*\n', cleaned) if p.strip()]
    chunks: list[str] = []
    current = ''

    def flush():
        nonlocal current
        if current.strip():
            chunks.append(current.strip())
        current = ''

    for para in paragraphs:
        if len(para) <= max_chars:
            candidate = f'{current}\n\n{para}' if current else para
            if len(candidate) <= max_chars:
                current = candidate
            else:
                flush()
                current = para
            continue

        # Paragraph exceeds max_chars; split on sentence boundaries.
        sentences = re.split(r'(?<=[.!?…])\s+|(?<=[.!?…]["\'\)\]])\s+', para)
        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue
            if len(sentence) > max_chars:
                flush()
                for part in _split_long_segment(sentence, max_chars):
                    chunks.append(part)
                continue
            candidate = f'{current} {sentence}' if current else sentence
            if len(candidate) <= max_chars:
                current = candidate
            else:
                flush()
                current = sentence
    flush()
    return chunks
