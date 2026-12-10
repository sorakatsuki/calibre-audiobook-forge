"""End-to-end EPUB-to-audiobook conversion pipeline."""

from dataclasses import dataclass, field
import os
import shutil
import tempfile
from typing import Callable

from .device_transfer import copy_files_to_directory, detect_kobo_devices
from .epub_parser import Chapter, parse_epub, split_text_chunks
from .packager import (
    ChapterAudio,
    concat_audio_chunks,
    find_ffmpeg,
    find_ffprobe,
    package_kobo_mp3z,
    package_m4b,
    package_mp3_folder,
    probe_duration_ms,
    sanitize_filename,
)
from .tts_engines import TTSEngine, TTSEngineError, create_engine


VALID_OUTPUT_FORMATS = (
    'kobo_mp3z',
    'm4b',
    'mp3_folder',
    'kobo_mp3z_and_m4b',
)


@dataclass
class ConversionOptions:
    """Configuration for a single book conversion run."""

    engine_id: str = 'edge_tts'
    output_format: str = 'kobo_mp3z'
    output_dir: str = ''
    bitrate: str = '96k'
    channels: int = 1
    max_chunk_chars: int = 1800
    kobo_max_mb: int = 180
    selected_chapter_indices: list[int] | None = None
    transfer_to_kobo: bool = False
    kobo_mount_path: str = ''
    extra_export_dir: str = ''
    engine_settings: dict = field(default_factory=dict)
    ffmpeg_path: str = ''


@dataclass
class ConversionResult:
    """Summary returned after converting and packaging a book."""

    output_files: list[str] = field(default_factory=list)
    kobo_copied_files: list[str] = field(default_factory=list)
    extra_copied_files: list[str] = field(default_factory=list)
    chapters_converted: int = 0
    total_duration_ms: int = 0
    warnings: list[str] = field(default_factory=list)


def _select_chapters(chapters: list[Chapter], selected_indices: list[int] | None) -> list[Chapter]:
    if selected_indices is not None:
        wanted = set(selected_indices)
        chosen = [ch for ch in chapters if ch.index in wanted]
    else:
        chosen = [ch for ch in chapters if ch.selected_by_default]
        if not chosen:
            chosen = list(chapters)
    if not chosen:
        raise ValueError('No chapters selected for conversion.')
    return chosen


def convert_epub_to_audiobook(
    epub_path: str,
    options: ConversionOptions,
    book_meta: dict | None = None,
    cover_bytes: bytes | None = None,
    progress_cb: Callable[[int, int, str], None] | None = None,
    log_cb: Callable[[str], None] | None = None,
    cancel_event=None,
    engine_override: TTSEngine | None = None,
) -> ConversionResult:
    """Convert an EPUB into one or more audiobook formats in a single TTS pass."""
    if options.output_format not in VALID_OUTPUT_FORMATS:
        raise ValueError(f'Unsupported output format: {options.output_format}')

    def log(msg: str):
        if log_cb is not None:
            log_cb(msg)

    def progress(current: int, total: int, message: str):
        if progress_cb is not None:
            progress_cb(current, total, message)

    def check_cancelled():
        if cancel_event is not None and cancel_event.is_set():
            raise TTSEngineError('Conversion cancelled by user.')

    ffmpeg = find_ffmpeg(options.ffmpeg_path)
    if not ffmpeg:
        raise RuntimeError(
            'FFmpeg was not found on PATH or in Audiobook Forge settings. '
            'Install FFmpeg to encode MP3/M4B audiobooks.'
        )
    ffprobe = find_ffprobe(ffmpeg)

    log(f'Parsing EPUB: {epub_path}')
    parsed = parse_epub(epub_path)
    chapters = _select_chapters(parsed.chapters, options.selected_chapter_indices)

    meta = dict(book_meta or {})
    title = (meta.get('title') or parsed.title or 'Untitled').strip()
    authors = meta.get('authors') or parsed.authors or ['Unknown Author']
    author_str = ', '.join(authors) if isinstance(authors, (list, tuple)) else str(authors)
    year = str(meta.get('year') or '').strip()
    description = (meta.get('description') or parsed.description or '').strip()

    out_dir = (options.output_dir or os.path.dirname(os.path.abspath(epub_path))).strip()
    os.makedirs(out_dir, exist_ok=True)

    engine = engine_override or create_engine(options.engine_id, options.engine_settings)
    log(f'Using TTS engine: {engine.option.display_name}')
    log(f'Chapters to narrate: {len(chapters)}')

    tmp_dir = tempfile.mkdtemp(prefix='af_work_')
    warnings: list[str] = []
    try:
        cover_path = None
        effective_cover = cover_bytes if cover_bytes is not None else parsed.cover_bytes
        if effective_cover:
            ext = parsed.cover_ext or '.jpg'
            cover_path = os.path.join(tmp_dir, f'cover{ext}')
            with open(cover_path, 'wb') as fh:
                fh.write(effective_cover)

        chapter_audios: list[ChapterAudio] = []
        total_chapters = len(chapters)
        for pos, ch in enumerate(chapters, start=1):
            check_cancelled()
            progress(pos - 1, total_chapters, f'Narrating {pos}/{total_chapters}: {ch.title}')
            log(f'[{pos}/{total_chapters}] Splitting chapter "{ch.title}" ({ch.char_count} chars)')

            chunks = split_text_chunks(ch.text, max_chars=options.max_chunk_chars)
            if not chunks:
                warnings.append(f'Skipped empty chapter: {ch.title}')
                continue

            chunk_files: list[str] = []
            for c_idx, chunk_text in enumerate(chunks, start=1):
                check_cancelled()
                chunk_out = os.path.join(tmp_dir, f'ch_{pos:03d}_part_{c_idx:03d}{engine.option.output_ext}')
                log(f'  Synthesizing chunk {c_idx}/{len(chunks)} ({len(chunk_text)} chars)...')
                engine.synthesize(chunk_text, chunk_out, cancel_event=cancel_event)
                chunk_files.append(chunk_out)

            check_cancelled()
            ch_mp3 = os.path.join(tmp_dir, f'chapter_{pos:03d}.mp3')
            ch_meta = {
                'title': ch.title,
                'artist': author_str,
                'album': title,
                'track': f'{pos}/{total_chapters}',
            }
            concat_audio_chunks(
                chunk_files,
                ch_mp3,
                ffmpeg_path=ffmpeg,
                bitrate=options.bitrate,
                channels=options.channels,
                metadata=ch_meta,
                cover_path=cover_path,
            )
            dur_ms = probe_duration_ms(ch_mp3, ffprobe_path=ffprobe)
            chapter_audios.append(
                ChapterAudio(index=pos, title=ch.title, audio_path=ch_mp3, duration_ms=dur_ms)
            )
            progress(pos, total_chapters, f'Completed {pos}/{total_chapters}: {ch.title}')

        if not chapter_audios:
            raise RuntimeError('No non-empty chapters were produced.')

        base_name = sanitize_filename(f'{title} - {author_str}', max_len=90)
        output_files: list[str] = []

        if options.output_format in ('kobo_mp3z', 'kobo_mp3z_and_m4b'):
            log('Packaging Kobo .mp3z archive(s)...')
            mp3z_files = package_kobo_mp3z(
                chapter_audios,
                output_dir=out_dir,
                base_name=base_name,
                max_archive_mb=options.kobo_max_mb,
            )
            output_files.extend(mp3z_files)

        if options.output_format in ('m4b', 'kobo_mp3z_and_m4b'):
            log('Packaging chaptered .m4b audiobook...')
            m4b_path = os.path.join(out_dir, f'{base_name}.m4b')
            package_m4b(
                chapter_audios,
                output_path=m4b_path,
                ffmpeg_path=ffmpeg,
                title=title,
                author=author_str,
                bitrate=options.bitrate,
                cover_path=cover_path,
                description=description,
                year=year,
            )
            output_files.append(m4b_path)

        if options.output_format == 'mp3_folder':
            log('Packaging numbered MP3 folder...')
            folder_path = package_mp3_folder(
                chapter_audios,
                output_dir=out_dir,
                folder_name=base_name,
            )
            output_files.append(folder_path)

        kobo_copied: list[str] = []
        if options.transfer_to_kobo:
            mp3z_outputs = [p for p in output_files if p.lower().endswith('.mp3z')]
            if not mp3z_outputs:
                warnings.append('Kobo transfer requested, but no .mp3z output was generated.')
            else:
                target_kobo = (options.kobo_mount_path or '').strip()
                if not target_kobo:
                    found = detect_kobo_devices()
                    if found:
                        target_kobo = found[0].target_dir
                if target_kobo and os.path.isdir(target_kobo):
                    log(f'Copying .mp3z file(s) to Kobo root: {target_kobo}')
                    kobo_copied = copy_files_to_directory(mp3z_outputs, target_kobo)
                else:
                    warnings.append('No connected Kobo e-reader was found for automatic transfer.')

        extra_copied: list[str] = []
        extra_dir = (options.extra_export_dir or '').strip()
        if extra_dir:
            if os.path.isdir(extra_dir):
                log(f'Copying outputs to export folder: {extra_dir}')
                extra_copied = copy_files_to_directory(output_files, extra_dir)
            else:
                warnings.append(f'Extra export folder does not exist: {extra_dir}')

        total_ms = sum(ch.duration_ms for ch in chapter_audios)
        return ConversionResult(
            output_files=output_files,
            kobo_copied_files=kobo_copied,
            extra_copied_files=extra_copied,
            chapters_converted=len(chapter_audios),
            total_duration_ms=total_ms,
            warnings=warnings,
        )
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
