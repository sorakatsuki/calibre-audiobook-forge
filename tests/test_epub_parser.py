import os
import tempfile
import unittest
import zipfile

from plugin.epub_parser import parse_epub, split_text_chunks


def _make_epub(path: str, version: str = '3'):
    with zipfile.ZipFile(path, 'w') as zf:
        zf.writestr('mimetype', 'application/epub+zip', compress_type=zipfile.ZIP_STORED)
        zf.writestr(
            'META-INF/container.xml',
            '<?xml version="1.0"?>'
            '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles>'
            '<rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
            '</rootfiles></container>',
        )
        nav_manifest = (
            '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
            if version == '3'
            else '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'
        )
        spine_attr = '' if version == '3' else ' toc="ncx"'
        nav_spine = '<itemref idref="nav"/>' if version == '3' else ''
        zf.writestr(
            'OEBPS/content.opf',
            f'<?xml version="1.0" encoding="utf-8"?>'
            f'<package xmlns="http://www.idpf.org/2007/opf" version="{version}.0">'
            f'<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            f'<dc:title>Test Novel &amp; Tales</dc:title>'
            f'<dc:creator>Jane Doe</dc:creator>'
            f'<dc:language>en</dc:language>'
            f'<dc:description>A test book.</dc:description>'
            f'<meta name="cover" content="cover-img"/>'
            f'</metadata>'
            f'<manifest>'
            f'<item id="cover-img" href="images/cover.png" media-type="image/png" properties="cover-image"/>'
            f'<item id="cov" href="cover.xhtml" media-type="application/xhtml+xml"/>'
            f'<item id="ch1" href="ch1.xhtml" media-type="application/xhtml+xml"/>'
            f'<item id="ch2" href="ch2.xhtml" media-type="application/xhtml+xml"/>'
            f'{nav_manifest}'
            f'</manifest>'
            f'<spine{spine_attr}>'
            f'{nav_spine}<itemref idref="cov"/><itemref idref="ch1"/><itemref idref="ch2"/>'
            f'</spine></package>',
        )
        zf.writestr('OEBPS/images/cover.png', b'\x89PNG\r\n\x1a\nFAKEPNG')
        if version == '3':
            zf.writestr(
                'OEBPS/nav.xhtml',
                '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops">'
                '<body><nav epub:type="toc"><ol>'
                '<li><a href="cover.xhtml">Copyright</a></li>'
                '<li><a href="ch1.xhtml">The Awakening</a></li>'
                '<li><a href="ch2.xhtml">Into the Mist</a></li>'
                '</ol></nav></body></html>',
            )
        else:
            zf.writestr(
                'OEBPS/toc.ncx',
                '<?xml version="1.0" encoding="utf-8"?>'
                '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/">'
                '<navMap>'
                '<navPoint id="p0"><navLabel><text>Copyright</text></navLabel><content src="cover.xhtml"/></navPoint>'
                '<navPoint id="p1"><navLabel><text>The Awakening</text></navLabel><content src="ch1.xhtml"/></navPoint>'
                '<navPoint id="p2"><navLabel><text>Into the Mist</text></navLabel><content src="ch2.xhtml"/></navPoint>'
                '</navMap></ncx>',
            )
        zf.writestr('OEBPS/cover.xhtml', '<html><body><p>Copyright 2026</p></body></html>')
        zf.writestr(
            'OEBPS/ch1.xhtml',
            '<html><head><title>Ignored</title><script>var x=1;</script><style>p{}</style></head>'
            '<body><h1>Chapter One</h1><p>Hello &amp; welcome! This is long enough to be a story chapter '
            'with plenty of text for testing boilerplate thresholds.</p>'
            '<p>Second paragraph follows here cleanly.</p></body></html>',
        )
        zf.writestr(
            'OEBPS/ch2.xhtml',
            '<html><body><p>Another full chapter with enough characters so that it is selected by default '
            'when parsed by Audiobook Forge.</p></body></html>',
        )


class TestEpubParser(unittest.TestCase):
    def test_parse_epub3_nav_and_boilerplate(self):
        with tempfile.TemporaryDirectory() as tmp:
            epub = os.path.join(tmp, 'v3.epub')
            _make_epub(epub, version='3')
            book = parse_epub(epub)
            self.assertEqual(book.title, 'Test Novel & Tales')
            self.assertEqual(book.authors, ['Jane Doe'])
            self.assertEqual(book.cover_bytes, b'\x89PNG\r\n\x1a\nFAKEPNG')
            self.assertEqual(book.cover_ext, '.png')
            self.assertEqual([c.title for c in book.chapters], ['Copyright', 'The Awakening', 'Into the Mist'])
            self.assertFalse(book.chapters[0].selected_by_default)
            self.assertTrue(book.chapters[1].selected_by_default)
            self.assertTrue(book.chapters[2].selected_by_default)
            self.assertNotIn('var x=1', book.chapters[1].text)
            self.assertIn('Hello & welcome!', book.chapters[1].text)
            self.assertIn('\n\nSecond paragraph follows here cleanly.', book.chapters[1].text)

    def test_parse_epub2_ncx(self):
        with tempfile.TemporaryDirectory() as tmp:
            epub = os.path.join(tmp, 'v2.epub')
            _make_epub(epub, version='2')
            book = parse_epub(epub)
            self.assertEqual([c.title for c in book.chapters], ['Copyright', 'The Awakening', 'Into the Mist'])

    def test_split_text_chunks_sentence_and_long_runon(self):
        para1 = 'Sentence one is short. Sentence two is also short. Sentence three wraps up.'
        para2 = 'A' * 140  # single unbroken token longer than max_chars
        chunks = split_text_chunks(f'{para1}\n\n{para2}', max_chars=60)
        self.assertTrue(all(len(c) <= 60 for c in chunks))
        self.assertIn('Sentence one is short.', chunks[0])
        self.assertEqual(''.join(c for c in chunks if set(c) == {'A'}), para2)


if __name__ == '__main__':
    unittest.main()
