import json
import math
import os
import struct
import subprocess
import tempfile
import unittest
import wave
import zipfile

from plugin.packager import (
    ChapterAudio,
    build_ffmetadata,
    concat_audio_chunks,
    find_ffmpeg,
    find_ffprobe,
    package_kobo_mp3z,
    package_m4b,
    package_mp3_folder,
    probe_duration_ms,
)


def _write_tone_wav(path: str, duration_s: float = 0.25, freq: float = 440.0, rate: int = 24000):
    n_frames = int(rate * duration_s)
    with wave.open(path, 'wb') as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        frames = bytearray()
        for i in range(n_frames):
            val = int(12000 * math.sin(2.0 * math.pi * freq * i / rate))
            frames.extend(struct.pack('<h', val))
        wf.writeframes(bytes(frames))


class TestPackagerIntegration(unittest.TestCase):
    def test_ffmetadata_escaping_and_timestamps(self):
        chapters = [
            ChapterAudio(1, 'Ch 1 = Start; #1', 'a.mp3', 1200),
            ChapterAudio(2, 'Ch 2: Next', 'b.mp3', 2300),
        ]
        meta = build_ffmetadata(chapters, title='Book=Title', author='A. Author')
        self.assertIn(';FFMETADATA1', meta)
        self.assertIn('title=Book\\=Title', meta)
        self.assertIn('START=0\nEND=1200\ntitle=Ch 1 \\= Start\\; \\#1', meta)
        self.assertIn('START=1200\nEND=3500\ntitle=Ch 2: Next', meta)

    def test_kobo_mp3z_zip_stored_and_split(self):
        with tempfile.TemporaryDirectory() as tmp:
            f1 = os.path.join(tmp, 'c1.mp3')
            f2 = os.path.join(tmp, 'c2.mp3')
            # Write ~700 KB each so 1 MiB threshold splits into 2 parts.
            with open(f1, 'wb') as fh:
                fh.write(b'\xff\xfb' + b'\x00' * (700 * 1024))
            with open(f2, 'wb') as fh:
                fh.write(b'\xff\xfb' + b'\x00' * (700 * 1024))

            chapters = [
                ChapterAudio(1, 'Intro', f1, 1000),
                ChapterAudio(2, 'Finale', f2, 1000),
            ]
            out_dir = os.path.join(tmp, 'out')
            parts = package_kobo_mp3z(chapters, out_dir, 'My Book', max_archive_mb=1)
            self.assertEqual(len(parts), 2)
            self.assertTrue(parts[0].endswith('(Part 1 of 2).mp3z'))
            self.assertTrue(parts[1].endswith('(Part 2 of 2).mp3z'))

            with zipfile.ZipFile(parts[0], 'r') as zf:
                infos = zf.infolist()
                self.assertEqual(len(infos), 1)
                self.assertEqual(infos[0].filename, '001 - Intro.mp3')
                self.assertEqual(infos[0].compress_type, zipfile.ZIP_STORED)

            # Single-archive check when limit is large
            single = package_kobo_mp3z(chapters, out_dir, 'Single Book', max_archive_mb=180)
            self.assertEqual(len(single), 1)
            with zipfile.ZipFile(single[0], 'r') as zf:
                self.assertEqual(zf.namelist(), ['001 - Intro.mp3', '002 - Finale.mp3'])

    def test_ffmpeg_concat_and_m4b_chapters_and_folder(self):
        ffmpeg = find_ffmpeg()
        ffprobe = find_ffprobe(ffmpeg)
        self.assertTrue(ffmpeg, 'ffmpeg must be available on PATH for integration tests')

        with tempfile.TemporaryDirectory() as tmp:
            w1 = os.path.join(tmp, 'w1.wav')
            w2 = os.path.join(tmp, 'w2.wav')
            _write_tone_wav(w1, 0.3, 440.0)
            _write_tone_wav(w2, 0.3, 554.37)

            ch1_mp3 = os.path.join(tmp, 'ch1.mp3')
            ch2_mp3 = os.path.join(tmp, 'ch2.mp3')
            concat_audio_chunks([w1, w2], ch1_mp3, ffmpeg_path=ffmpeg, bitrate='64k', metadata={'title': 'Ch1'})
            concat_audio_chunks([w1], ch2_mp3, ffmpeg_path=ffmpeg, bitrate='64k', metadata={'title': 'Ch2'})

            d1 = probe_duration_ms(ch1_mp3, ffprobe_path=ffprobe)
            d2 = probe_duration_ms(ch2_mp3, ffprobe_path=ffprobe)
            self.assertGreater(d1, 400)
            self.assertGreater(d2, 200)

            chapters = [
                ChapterAudio(1, 'Chapter One', ch1_mp3, d1),
                ChapterAudio(2, 'Chapter Two', ch2_mp3, d2),
            ]
            m4b = os.path.join(tmp, 'book.m4b')
            package_m4b(chapters, m4b, ffmpeg_path=ffmpeg, title='Demo Book', author='Demo Author', bitrate='64k')
            self.assertTrue(os.path.isfile(m4b))

            probe_proc = subprocess.run(
                [ffprobe, '-v', 'quiet', '-print_format', 'json', '-show_chapters', '-show_format', m4b],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                check=True,
            )
            info = json.loads(probe_proc.stdout.decode('utf-8'))
            chap_titles = [c['tags']['title'] for c in info['chapters']]
            self.assertEqual(chap_titles, ['Chapter One', 'Chapter Two'])
            self.assertEqual(info['format']['tags']['title'], 'Demo Book')

            folder = package_mp3_folder(chapters, tmp, 'FolderBook')
            self.assertTrue(os.path.isfile(os.path.join(folder, '001 - Chapter One.mp3')))
            self.assertTrue(os.path.isfile(os.path.join(folder, 'playlist.m3u')))


if __name__ == '__main__':
    unittest.main()
