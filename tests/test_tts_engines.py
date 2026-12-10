from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
import tempfile
import threading
import unittest

from plugin.tts_engines import (
    ENGINE_REGISTRY,
    EdgeTTSEngine,
    KokoroEngine,
    OpenAICompatibleEngine,
    PiperEngine,
    TTSEngineError,
    check_all_engines,
    create_engine,
)


class _MockSpeechHandler(BaseHTTPRequestHandler):
    last_request = None
    status_code = 200
    response_body = b'ID3FAKEAUDIO'

    def do_POST(self):
        length = int(self.headers.get('Content-Length', 0))
        raw = self.rfile.read(length)
        _MockSpeechHandler.last_request = {
            'path': self.path,
            'auth': self.headers.get('Authorization'),
            'payload': json.loads(raw.decode('utf-8')),
        }
        self.send_response(self.status_code)
        self.end_headers()
        self.wfile.write(self.response_body)

    def log_message(self, format, *args):
        return


class TestTTSEngines(unittest.TestCase):
    def test_registry_and_factory(self):
        self.assertEqual(
            set(ENGINE_REGISTRY.keys()),
            {'edge_tts', 'kokoro', 'piper', 'openai_compatible'},
        )
        eng = create_engine('edge_tts', {'edge_voice': 'en-US-AriaNeural'})
        self.assertIsInstance(eng, EdgeTTSEngine)
        with self.assertRaises(ValueError):
            create_engine('nonexistent')

    def test_edge_rate_and_command(self):
        self.assertEqual(EdgeTTSEngine.format_rate(1.0), '+0%')
        self.assertEqual(EdgeTTSEngine.format_rate(1.25), '+25%')
        self.assertEqual(EdgeTTSEngine.format_rate(0.85), '-15%')
        eng = EdgeTTSEngine({'external_python': os.path.abspath(__file__), 'edge_voice': 'en-GB-SoniaNeural', 'edge_speed': 1.1})
        # Force command base via external_python pointing at an existing file
        cmd = eng.build_command('in.txt', 'out.mp3')
        self.assertIn('en-GB-SoniaNeural', cmd)
        self.assertIn('--rate=+10%', cmd)

    def test_kokoro_and_piper_command_building(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_py = os.path.join(tmp, 'python.exe')
            fake_piper = os.path.join(tmp, 'piper.exe')
            fake_model = os.path.join(tmp, 'en_US.onnx')
            for p in (fake_py, fake_piper, fake_model):
                with open(p, 'wb') as fh:
                    fh.write(b'x')

            kokoro = KokoroEngine({
                'external_python': fake_py,
                'kokoro_voice': 'af_sky',
                'kokoro_speed': 1.2,
                'kokoro_cuda': True,
            })
            kcmd = kokoro.build_command('text.txt', 'out.wav')
            self.assertIn('--voice', kcmd)
            self.assertIn('af_sky', kcmd)
            self.assertIn('--cuda', kcmd)

            piper = PiperEngine({
                'piper_binary': fake_piper,
                'piper_model': fake_model,
                'piper_speed': 1.25,
                'piper_speaker': '2',
            })
            pcmd = piper.build_command('out.wav')
            self.assertIn('--length_scale', pcmd)
            self.assertIn('0.800', pcmd)
            self.assertIn('--speaker', pcmd)
            self.assertIn('2', pcmd)
            self.assertTrue(piper.check_available().available)

    def test_openai_compatible_http_client(self):
        server = HTTPServer(('127.0.0.1', 0), _MockSpeechHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            _MockSpeechHandler.status_code = 200
            _MockSpeechHandler.response_body = b'ID3TESTDATA'
            eng = OpenAICompatibleEngine({
                'openai_base_url': f'http://127.0.0.1:{port}/v1',
                'openai_api_key': 'secret-key',
                'openai_model': 'kokoro',
                'openai_voice': 'af_heart',
                'openai_speed': 1.15,
            })
            with tempfile.TemporaryDirectory() as tmp:
                out = os.path.join(tmp, 'speech.mp3')
                eng.synthesize('Hello world.', out)
                with open(out, 'rb') as fh:
                    self.assertEqual(fh.read(), b'ID3TESTDATA')
            self.assertEqual(_MockSpeechHandler.last_request['path'], '/v1/audio/speech')
            self.assertEqual(_MockSpeechHandler.last_request['auth'], 'Bearer secret-key')
            self.assertEqual(_MockSpeechHandler.last_request['payload']['voice'], 'af_heart')

            _MockSpeechHandler.status_code = 500
            _MockSpeechHandler.response_body = b'boom'
            with tempfile.TemporaryDirectory() as tmp:
                with self.assertRaises(TTSEngineError):
                    eng.synthesize('Fail', os.path.join(tmp, 'fail.mp3'))
        finally:
            server.shutdown()
            server.server_close()

    def test_check_all_engines_returns_four(self):
        statuses = check_all_engines({'openai_base_url': ''})
        self.assertEqual(len(statuses), 4)


if __name__ == '__main__':
    unittest.main()
