import math
import os
import struct
import tempfile
import threading
import unittest
import wave
import zipfile

from plugin.pipeline import ConversionOptions, convert_epub_to_audiobook
from plugin.tts_engines import EngineOption, EngineStatus, TTSEngine, TTSEngineError


class _FakeWavEngine(TTSEngine):
    option = EngineOption(
        engine_id='fake_wav',
        display_name='Fake WAV Engine',
        description='Test double producing short WAV tones',
        default_voice='test',
        voices=('test',),
        output_ext='.wav',
    )

    def __init__(self):
        super().__init__({})
        self.calls: list[str] = []

    def check_available(self) -> EngineStatus:
        return EngineStatus('fake_wav', 'Fake WAV Engine', True, 'ok')

    def synthesize(self, text: str, output_path: str, cancel_event=None) -> str:
        if cancel_event is not None and cancel_event.is_set():
            raise TTSEngineError('Cancelled')
        self.calls.append(text)
        rate = 24000
        n_frames = int(rate * 0.2)
        with wave.open(output_path, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            buf = bytearray()
            for i in range(n_frames):
                val = int(10000 * math.sin(2.0 * math.pi * 440.0 * i / rate))
                buf.extend(struct.pack('<h', val))
            wf.writeframes(bytes(buf))
        return output_path


def _create_test_epub(path: str):
    with zipfile.ZipFile(path, 'w') as zf:
        zf.writestr('mimetype', 'application/epub+zip', compress_type=zipfile.ZIP_STORED)
        zf.writestr(
            'META-INF/container.xml',
            '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>',
        )
        zf.writestr(
            'content.opf',
            '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0">'
            '<metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            '<dc:title>Pipeline Tale</dc:title><dc:creator>Alben</dc:creator></metadata>'
            '<manifest>'
            '<item id="c1" href="c1.xhtml" media-type="application/xhtml+xml"/>'
            '<item id="c2" href="c2.xhtml" media-type="application/xhtml+xml"/>'
            '</manifest>'
            '<spine><itemref idref="c1"/><itemref idref="c2"/></spine></package>',
        )
        long_body = 'This is a sufficiently long test chapter sentence for TTS conversion. ' * 3
        zf.writestr('c1.xhtml', f'<html><body><h1>Part One</h1><p>{long_body}</p></body></html>')
        zf.writestr('c2.xhtml', f'<html><body><h1>Part Two</h1><p>{long_body}</p></body></html>')


class TestPipeline(unittest.TestCase):
    def test_single_pass_kobo_mp3z_and_m4b_with_kobo_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            epub = os.path.join(tmp, 'sample.epub')
            _create_test_epub(epub)
            out_dir = os.path.join(tmp, 'out')
            kobo_dir = os.path.join(tmp, 'kobo_root')
            os.makedirs(kobo_dir)

            engine = _FakeWavEngine()
            opts = ConversionOptions(
                output_format='kobo_mp3z_and_m4b',
                output_dir=out_dir,
                bitrate='64k',
                transfer_to_kobo=True,
                kobo_mount_path=kobo_dir,
            )
            progress_events = []
            res = convert_epub_to_audiobook(
                epub,
                opts,
                progress_cb=lambda c, t, m: progress_events.append((c, t, m)),
                engine_override=engine,
            )
            self.assertEqual(res.chapters_converted, 2)
            self.assertEqual(len(engine.calls), 2)
            self.assertTrue(any(p.endswith('.mp3z') for p in res.output_files))
            self.assertTrue(any(p.endswith('.m4b') for p in res.output_files))
            self.assertEqual(len(res.kobo_copied_files), 1)
            self.assertTrue(os.path.isfile(res.kobo_copied_files[0]))
            self.assertGreater(res.total_duration_ms, 200)
            self.assertTrue(progress_events)

    def test_cancellation_stops_before_packaging(self):
        with tempfile.TemporaryDirectory() as tmp:
            epub = os.path.join(tmp, 'sample.epub')
            _create_test_epub(epub)
            ev = threading.Event()
            ev.set()
            opts = ConversionOptions(output_format='kobo_mp3z', output_dir=tmp)
            with self.assertRaises(TTSEngineError):
                convert_epub_to_audiobook(epub, opts, cancel_event=ev, engine_override=_FakeWavEngine())


if __name__ == '__main__':
    unittest.main()
