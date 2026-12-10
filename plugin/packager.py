"""Audio concatenation and packaging for Kobo (.mp3z), M4B, and MP3 folders."""

from dataclasses import dataclass
import os
import re
import shutil
import subprocess
import tempfile
import wave
import zipfile


_CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


@dataclass
class ChapterAudio:
    """Represents one synthesized and normalized chapter MP3 file."""

    index: int
    title: str
    audio_path: str
    duration_ms: int


def sanitize_filename(name: str, max_len: int = 80) -> str:
    """Return a filesystem- and Kobo-safe filename stem."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', '', (name or '').strip())
    cleaned = re.sub(r'\s+', ' ', cleaned).strip(' .')
    if not cleaned:
        cleaned = 'Untitled'
    return cleaned[:max_len].rstrip(' .')


def find_ffmpeg(configured_path: str = '') -> str:
    cfg = (configured_path or '').strip()
    if cfg and os.path.isfile(cfg):
        return cfg
    return shutil.which('ffmpeg') or ''


def find_ffprobe(ffmpeg_path: str = '') -> str:
    if ffmpeg_path:
        ff_dir = os.path.dirname(ffmpeg_path)
        for name in ('ffprobe.exe', 'ffprobe'):
            cand = os.path.join(ff_dir, name)
            if os.path.isfile(cand):
                return cand
    return shutil.which('ffprobe') or ''


def _run_ffmpeg(cmd: list[str], label: str) -> subprocess.CompletedProcess:
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=_CREATE_NO_WINDOW,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode('utf-8', errors='replace').strip()
        raise RuntimeError(f'{label} failed (exit {proc.returncode}): {err[-800:]}')
    return proc


def probe_duration_ms(audio_path: str, ffprobe_path: str = '') -> int:
    """Return audio duration in milliseconds via ffprobe or WAV header fallback."""
    if not os.path.isfile(audio_path):
        raise FileNotFoundError(f'Audio file not found: {audio_path}')

    probe = ffprobe_path or find_ffprobe()
    if probe:
        cmd = [
            probe,
            '-v', 'error',
            '-show_entries', 'format=duration',
            '-of', 'default=noprint_wrappers=1:nokey=1',
            audio_path,
        ]
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            creationflags=_CREATE_NO_WINDOW,
        )
        if proc.returncode == 0:
            raw = proc.stdout.decode('utf-8', errors='replace').strip()
            try:
                return max(1, int(round(float(raw) * 1000.0)))
            except ValueError:
                pass

    if audio_path.lower().endswith('.wav'):
        with wave.open(audio_path, 'rb') as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate > 0:
                return max(1, int(round((frames / float(rate)) * 1000.0)))

    raise RuntimeError(f'Unable to determine duration of {audio_path}; ensure ffprobe is installed.')


def concat_audio_chunks(
    chunk_paths: list[str],
    output_mp3: str,
    ffmpeg_path: str,
    bitrate: str = '96k',
    channels: int = 1,
    sample_rate: int = 24000,
    metadata: dict | None = None,
    cover_path: str | None = None,
) -> str:
    """Normalize and concatenate chunk audio files into a single chapter MP3."""
    if not chunk_paths:
        raise ValueError('No audio chunks provided.')
    if not ffmpeg_path:
        raise RuntimeError('ffmpeg executable not found.')

    os.makedirs(os.path.dirname(os.path.abspath(output_mp3)), exist_ok=True)
    cmd: list[str] = [ffmpeg_path, '-y']
    for path in chunk_paths:
        cmd.extend(['-i', path])

    has_cover = bool(cover_path and os.path.isfile(cover_path))
    if has_cover:
        cmd.extend(['-i', cover_path])

    if len(chunk_paths) == 1:
        cmd.extend(['-map', '0:a:0'])
    else:
        filter_inputs = ''.join(f'[{i}:a]' for i in range(len(chunk_paths)))
        filter_expr = f'{filter_inputs}concat=n={len(chunk_paths)}:v=0:a=1[aout]'
        cmd.extend(['-filter_complex', filter_expr, '-map', '[aout]'])

    if has_cover:
        cover_idx = len(chunk_paths)
        cmd.extend(['-map', f'{cover_idx}:v:0', '-c:v', 'copy', '-disposition:v:0', 'attached_pic'])

    cmd.extend([
        '-c:a', 'libmp3lame',
        '-b:a', bitrate,
        '-ac', str(int(channels)),
        '-ar', str(int(sample_rate)),
        '-id3v2_version', '3',
    ])

    for k, v in (metadata or {}).items():
        if v is not None and str(v).strip():
            cmd.extend(['-metadata', f'{k}={v}'])

    cmd.append(output_mp3)
    _run_ffmpeg(cmd, 'Chapter MP3 encoding')
    return output_mp3


def package_kobo_mp3z(
    chapters: list[ChapterAudio],
    output_dir: str,
    base_name: str,
    max_archive_mb: int = 180,
) -> list[str]:
    """Package chapter MP3s into one or more Kobo-compatible .mp3z archives.

    Kobo's built-in player reads ZIP archives renamed to ``.mp3z`` placed in
    the e-reader's root directory. Using ``ZIP_STORED`` avoids pointless
    recompression overhead on MP3 files and speeds up Kobo extraction/playback.
    """
    if not chapters:
        raise ValueError('No chapters provided for Kobo .mp3z packaging.')

    os.makedirs(output_dir, exist_ok=True)
    safe_base = sanitize_filename(base_name, max_len=90)
    limit_bytes = max_archive_mb * 1024 * 1024 if max_archive_mb and max_archive_mb > 0 else 0

    buckets: list[list[tuple[ChapterAudio, str]]] = [[]]
    current_size = 0
    for idx, ch in enumerate(chapters, start=1):
        entry_name = f'{idx:03d} - {sanitize_filename(ch.title, max_len=60)}.mp3'
        ch_size = os.path.getsize(ch.audio_path)
        if limit_bytes > 0 and buckets[-1] and (current_size + ch_size > limit_bytes):
            buckets.append([])
            current_size = 0
        buckets[-1].append((ch, entry_name))
        current_size += ch_size

    out_paths: list[str] = []
    total_parts = len(buckets)
    for part_idx, bucket in enumerate(buckets, start=1):
        if total_parts == 1:
            filename = f'{safe_base}.mp3z'
        else:
            filename = f'{safe_base} (Part {part_idx} of {total_parts}).mp3z'
        archive_path = os.path.join(output_dir, filename)
        with zipfile.ZipFile(archive_path, 'w', compression=zipfile.ZIP_STORED) as zf:
            for ch, entry_name in bucket:
                zf.write(ch.audio_path, arcname=entry_name)
        out_paths.append(archive_path)
    return out_paths


def _escape_ffmeta(value: str) -> str:
    return (
        str(value or '')
        .replace('\\', '\\\\')
        .replace('=', '\\=')
        .replace(';', '\\;')
        .replace('#', '\\#')
        .replace('\r\n', ' ')
        .replace('\n', ' ')
    )


def build_ffmetadata(
    chapters: list[ChapterAudio],
    title: str,
    author: str,
    album: str = '',
    year: str = '',
    description: str = '',
) -> str:
    """Build an FFmpeg `;FFMETADATA1` document with millisecond chapter markers."""
    lines = [
        ';FFMETADATA1',
        f'title={_escape_ffmeta(title)}',
        f'artist={_escape_ffmeta(author)}',
        f'album_artist={_escape_ffmeta(author)}',
        f'album={_escape_ffmeta(album or title)}',
        'genre=Audiobook',
    ]
    if year:
        lines.append(f'date={_escape_ffmeta(year)}')
    if description:
        lines.append(f'comment={_escape_ffmeta(description)}')

    cursor_ms = 0
    for ch in chapters:
        dur = max(1, int(ch.duration_ms))
        start = cursor_ms
        end = cursor_ms + dur
        lines.extend([
            '',
            '[CHAPTER]',
            'TIMEBASE=1/1000',
            f'START={start}',
            f'END={end}',
            f'title={_escape_ffmeta(ch.title)}',
        ])
        cursor_ms = end
    return '\n'.join(lines) + '\n'


def package_m4b(
    chapters: list[ChapterAudio],
    output_path: str,
    ffmpeg_path: str,
    title: str,
    author: str,
    bitrate: str = '64k',
    cover_path: str | None = None,
    description: str = '',
    year: str = '',
) -> str:
    """Bundle chapter audio files into a chaptered `.m4b` audiobook."""
    if not chapters:
        raise ValueError('No chapters provided for M4B packaging.')
    if not ffmpeg_path:
        raise RuntimeError('ffmpeg executable not found.')

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    tmp_dir = tempfile.mkdtemp(prefix='af_m4b_')
    try:
        concat_txt = os.path.join(tmp_dir, 'chapters.txt')
        with open(concat_txt, 'w', encoding='utf-8') as fh:
            for ch in chapters:
                escaped = os.path.abspath(ch.audio_path).replace('\\', '/').replace("'", "'\\''")
                fh.write(f"file '{escaped}'\n")

        meta_txt = os.path.join(tmp_dir, 'ffmetadata.txt')
        with open(meta_txt, 'w', encoding='utf-8') as fh:
            fh.write(build_ffmetadata(chapters, title=title, author=author, year=year, description=description))

        cmd = [
            ffmpeg_path, '-y',
            '-f', 'concat', '-safe', '0', '-i', concat_txt,
            '-i', meta_txt,
        ]
        has_cover = bool(cover_path and os.path.isfile(cover_path))
        if has_cover:
            cmd.extend(['-i', cover_path])

        cmd.extend(['-map_metadata', '1', '-map_chapters', '1', '-map', '0:a:0'])
        if has_cover:
            cmd.extend(['-map', '2:v:0', '-c:v', 'mjpeg', '-disposition:v:0', 'attached_pic'])

        cmd.extend([
            '-c:a', 'aac',
            '-b:a', bitrate,
            '-movflags', '+faststart',
            '-f', 'ipod',
            output_path,
        ])
        _run_ffmpeg(cmd, 'M4B audiobook packaging')
        return output_path
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def package_mp3_folder(
    chapters: list[ChapterAudio],
    output_dir: str,
    folder_name: str,
) -> str:
    """Write sequentially numbered chapter MP3s and an M3U playlist into a folder."""
    if not chapters:
        raise ValueError('No chapters provided for MP3 folder packaging.')

    safe_folder = sanitize_filename(folder_name, max_len=90)
    target_dir = os.path.join(output_dir, safe_folder)
    os.makedirs(target_dir, exist_ok=True)

    playlist_entries: list[str] = ['#EXTM3U']
    for idx, ch in enumerate(chapters, start=1):
        fname = f'{idx:03d} - {sanitize_filename(ch.title, max_len=60)}.mp3'
        dest = os.path.join(target_dir, fname)
        shutil.copy2(ch.audio_path, dest)
        secs = max(1, int(round(ch.duration_ms / 1000.0)))
        playlist_entries.append(f'#EXTINF:{secs},{ch.title}')
        playlist_entries.append(fname)

    m3u_path = os.path.join(target_dir, 'playlist.m3u')
    with open(m3u_path, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(playlist_entries) + '\n')
    return target_dir
