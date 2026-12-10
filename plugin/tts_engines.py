"""Pluggable Text-to-Speech engine abstractions and backends."""

from dataclasses import dataclass
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request


_CREATE_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


@dataclass(frozen=True)
class EngineOption:
    """Descriptor for an available TTS engine."""

    engine_id: str
    display_name: str
    description: str
    default_voice: str
    voices: tuple[str, ...]
    output_ext: str


@dataclass
class EngineStatus:
    """Availability status returned by check_available()."""

    engine_id: str
    display_name: str
    available: bool
    detail: str


class TTSEngineError(RuntimeError):
    """Raised when synthesis fails or a backend is misconfigured."""


def _find_python(configured_python: str = '') -> str:
    cfg = (configured_python or '').strip()
    if cfg and os.path.isfile(cfg):
        return cfg
    # Inside Calibre, sys.executable may be calibre.exe/calibre-debug.exe, not python.
    exe_name = os.path.basename(sys.executable).lower()
    if exe_name.startswith('python'):
        return sys.executable
    for candidate in ('python', 'python3', 'py'):
        found = shutil.which(candidate)
        if found:
            return found
    return ''


def _run_subprocess(cmd: list[str], stdin_bytes: bytes | None = None, cancel_event=None) -> subprocess.CompletedProcess:
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE if stdin_bytes is not None else None,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=_CREATE_NO_WINDOW,
    )
    if cancel_event is not None and cancel_event.is_set():
        proc.kill()
        raise TTSEngineError('Synthesis cancelled by user.')
    stdout, stderr = proc.communicate(input=stdin_bytes)
    if cancel_event is not None and cancel_event.is_set():
        raise TTSEngineError('Synthesis cancelled by user.')
    if proc.returncode != 0:
        err = (stderr or b'').decode('utf-8', errors='replace').strip()
        out = (stdout or b'').decode('utf-8', errors='replace').strip()
        raise TTSEngineError(f'Command {cmd[0]} failed (exit {proc.returncode}): {err or out}')
    return subprocess.CompletedProcess(cmd, proc.returncode, stdout, stderr)


class TTSEngine:
    """Base class for TTS backends."""

    option: EngineOption

    def __init__(self, settings: dict | None = None):
        self.settings = dict(settings or {})

    def check_available(self) -> EngineStatus:
        raise NotImplementedError

    def synthesize(self, text: str, output_path: str, cancel_event=None) -> str:
        raise NotImplementedError


class EdgeTTSEngine(TTSEngine):
    """Free Microsoft Edge neural TTS via the `edge-tts` CLI or Python module."""

    option = EngineOption(
        engine_id='edge_tts',
        display_name='Edge TTS (Online, Free)',
        description='High-quality Microsoft neural voices via edge-tts. Requires internet.',
        default_voice='en-US-AndrewMultilingualNeural',
        voices=(
            'en-US-AndrewMultilingualNeural',
            'en-US-AvaMultilingualNeural',
            'en-US-AriaNeural',
            'en-US-GuyNeural',
            'en-GB-SoniaNeural',
            'en-GB-RyanNeural',
            'en-AU-NatashaNeural',
        ),
        output_ext='.mp3',
    )

    @staticmethod
    def format_rate(speed: float) -> str:
        pct = round((float(speed) - 1.0) * 100)
        return f'+{pct}%' if pct >= 0 else f'{pct}%'

    def _resolve_command_base(self) -> list[str]:
        cli = shutil.which('edge-tts')
        if cli:
            return [cli]
        py = _find_python(self.settings.get('external_python', ''))
        if py:
            return [py, '-m', 'edge_tts']
        return []

    def check_available(self) -> EngineStatus:
        cli = shutil.which('edge-tts')
        if cli:
            return EngineStatus(self.option.engine_id, self.option.display_name, True, f'Using CLI: {cli}')
        py = _find_python(self.settings.get('external_python', ''))
        if not py:
            return EngineStatus(
                self.option.engine_id,
                self.option.display_name,
                False,
                'Neither `edge-tts` on PATH nor an external Python interpreter was found.',
            )
        try:
            proc = _run_subprocess([py, '-c', 'import edge_tts; print(edge_tts.__file__)'])
            loc = proc.stdout.decode('utf-8', errors='replace').strip()
            return EngineStatus(self.option.engine_id, self.option.display_name, True, f'Ready via {py} ({loc})')
        except TTSEngineError:
            return EngineStatus(
                self.option.engine_id,
                self.option.display_name,
                False,
                f'`edge_tts` is not installed in {py}. Install with: pip install edge-tts',
            )

    def build_command(self, text_path: str, output_path: str) -> list[str]:
        base = self._resolve_command_base()
        if not base:
            raise TTSEngineError('edge-tts CLI and external Python are not configured.')
        voice = (self.settings.get('edge_voice') or self.option.default_voice).strip()
        speed = float(self.settings.get('edge_speed', 1.0))
        return base + [
            '--voice', voice,
            f'--rate={self.format_rate(speed)}',
            '--file', text_path,
            '--write-media', output_path,
        ]

    def synthesize(self, text: str, output_path: str, cancel_event=None) -> str:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        fd, tmp_txt = tempfile.mkstemp(suffix='.txt', prefix='af_edge_')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as fh:
                fh.write(text)
            cmd = self.build_command(tmp_txt, output_path)
            _run_subprocess(cmd, cancel_event=cancel_event)
        finally:
            if os.path.exists(tmp_txt):
                os.remove(tmp_txt)
        if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
            raise TTSEngineError('Edge TTS did not produce an audio file.')
        return output_path


class KokoroEngine(TTSEngine):
    """Local offline neural TTS via Kokoro-82M (`kokoro-onnx` or `kokoro`)."""

    option = EngineOption(
        engine_id='kokoro',
        display_name='Kokoro-82M (Offline Neural)',
        description='Natural local neural voices using kokoro-onnx or PyTorch kokoro.',
        default_voice='af_heart',
        voices=(
            'af_heart',
            'af_sky',
            'af_bella',
            'af_nicole',
            'af_sarah',
            'am_michael',
            'am_adam',
            'bf_emma',
            'bm_george',
        ),
        output_ext='.wav',
    )

    def _worker_path(self) -> str:
        override = (self.settings.get('kokoro_worker_path') or '').strip()
        if override and os.path.isfile(override):
            return override
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'worker_kokoro.py')

    def check_available(self) -> EngineStatus:
        py = _find_python(self.settings.get('external_python', ''))
        if not py:
            return EngineStatus(
                self.option.engine_id,
                self.option.display_name,
                False,
                'External Python path not configured or not found.',
            )
        worker = self._worker_path()
        if not os.path.isfile(worker):
            return EngineStatus(
                self.option.engine_id,
                self.option.display_name,
                False,
                f'Kokoro worker script not found at {worker}',
            )
        check_code = (
            'import importlib.util, sys; '
            'ok = bool(importlib.util.find_spec("kokoro_onnx") or importlib.util.find_spec("kokoro")); '
            'sys.exit(0 if ok else 1)'
        )
        try:
            _run_subprocess([py, '-c', check_code])
            return EngineStatus(self.option.engine_id, self.option.display_name, True, f'Ready via {py}')
        except TTSEngineError:
            return EngineStatus(
                self.option.engine_id,
                self.option.display_name,
                False,
                f'Neither `kokoro-onnx` nor `kokoro` is installed in {py}.',
            )

    def build_command(self, text_path: str, output_path: str) -> list[str]:
        py = _find_python(self.settings.get('external_python', ''))
        if not py:
            raise TTSEngineError('External Python interpreter is required for Kokoro TTS.')
        worker = self._worker_path()
        if not os.path.isfile(worker):
            raise TTSEngineError(f'Kokoro worker script not found: {worker}')

        cmd = [
            py, worker,
            '--text-file', text_path,
            '--output', output_path,
            '--voice', (self.settings.get('kokoro_voice') or self.option.default_voice).strip(),
            '--speed', str(float(self.settings.get('kokoro_speed', 1.0))),
            '--lang', (self.settings.get('kokoro_lang') or 'en-us').strip(),
        ]
        if self.settings.get('kokoro_cuda'):
            cmd.append('--cuda')
        model_path = (self.settings.get('kokoro_model_path') or '').strip()
        voices_path = (self.settings.get('kokoro_voices_path') or '').strip()
        if model_path:
            cmd.extend(['--model-path', model_path])
        if voices_path:
            cmd.extend(['--voices-path', voices_path])
        return cmd

    def synthesize(self, text: str, output_path: str, cancel_event=None) -> str:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        fd, tmp_txt = tempfile.mkstemp(suffix='.txt', prefix='af_kokoro_')
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as fh:
                fh.write(text)
            cmd = self.build_command(tmp_txt, output_path)
            _run_subprocess(cmd, cancel_event=cancel_event)
        finally:
            if os.path.exists(tmp_txt):
                os.remove(tmp_txt)
        if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
            raise TTSEngineError('Kokoro worker did not produce an audio file.')
        return output_path


class PiperEngine(TTSEngine):
    """Fast CPU-friendly local offline TTS via Piper CLI."""

    option = EngineOption(
        engine_id='piper',
        display_name='Piper TTS (Offline, Fast CPU)',
        description='Ultra-fast offline ONNX voices via the piper executable.',
        default_voice='en_US-lessac-medium',
        voices=('en_US-lessac-medium', 'en_US-amy-medium', 'en_GB-alan-medium'),
        output_ext='.wav',
    )

    def _find_piper(self) -> str:
        cfg = (self.settings.get('piper_binary') or '').strip()
        if cfg and os.path.isfile(cfg):
            return cfg
        return shutil.which('piper') or ''

    def check_available(self) -> EngineStatus:
        binary = self._find_piper()
        model = (self.settings.get('piper_model') or '').strip()
        if not binary:
            return EngineStatus(
                self.option.engine_id,
                self.option.display_name,
                False,
                'Piper executable not found on PATH or in settings.',
            )
        if not model or not os.path.isfile(model):
            return EngineStatus(
                self.option.engine_id,
                self.option.display_name,
                False,
                f'Piper binary found ({binary}), but `.onnx` voice model path is missing or invalid.',
            )
        return EngineStatus(self.option.engine_id, self.option.display_name, True, f'Ready ({binary})')

    def build_command(self, output_path: str) -> list[str]:
        binary = self._find_piper()
        if not binary:
            raise TTSEngineError('Piper binary not found. Configure Piper Binary Path in settings.')
        model = (self.settings.get('piper_model') or '').strip()
        if not model or not os.path.isfile(model):
            raise TTSEngineError('Piper ONNX voice model path is missing or does not exist.')
        speed = max(0.25, min(4.0, float(self.settings.get('piper_speed', 1.0))))
        length_scale = 1.0 / speed
        cmd = [
            binary,
            '--model', model,
            '--output_file', output_path,
            '--length_scale', f'{length_scale:.3f}',
        ]
        speaker = str(self.settings.get('piper_speaker', '')).strip()
        if speaker:
            cmd.extend(['--speaker', speaker])
        return cmd

    def synthesize(self, text: str, output_path: str, cancel_event=None) -> str:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        cmd = self.build_command(output_path)
        _run_subprocess(cmd, stdin_bytes=text.encode('utf-8'), cancel_event=cancel_event)
        if not os.path.isfile(output_path) or os.path.getsize(output_path) == 0:
            raise TTSEngineError('Piper did not produce an audio file.')
        return output_path


class OpenAICompatibleEngine(TTSEngine):
    """Zero-dependency HTTP client for OpenAI-compatible /audio/speech endpoints."""

    option = EngineOption(
        engine_id='openai_compatible',
        display_name='OpenAI-Compatible API (Local / Cloud)',
        description='Calls /audio/speech on Kokoro-FastAPI, OpenedAI-Speech, or OpenAI.',
        default_voice='alloy',
        voices=('alloy', 'echo', 'fable', 'onyx', 'nova', 'shimmer', 'af_heart', 'af_sky'),
        output_ext='.mp3',
    )

    def check_available(self) -> EngineStatus:
        base_url = (self.settings.get('openai_base_url') or '').strip()
        if not base_url:
            return EngineStatus(
                self.option.engine_id,
                self.option.display_name,
                False,
                'Base URL is empty.',
            )
        if 'api.openai.com' in base_url.lower() and not (self.settings.get('openai_api_key') or '').strip():
            return EngineStatus(
                self.option.engine_id,
                self.option.display_name,
                False,
                'OpenAI API key is required for api.openai.com.',
            )
        return EngineStatus(
            self.option.engine_id,
            self.option.display_name,
            True,
            f'Configured endpoint: {base_url}',
        )

    def synthesize(self, text: str, output_path: str, cancel_event=None) -> str:
        if cancel_event is not None and cancel_event.is_set():
            raise TTSEngineError('Synthesis cancelled by user.')

        base_url = (self.settings.get('openai_base_url') or 'http://localhost:8880/v1').strip().rstrip('/')
        endpoint = base_url if base_url.endswith('/audio/speech') else f'{base_url}/audio/speech'
        payload = {
            'model': (self.settings.get('openai_model') or 'kokoro').strip(),
            'input': text,
            'voice': (self.settings.get('openai_voice') or self.option.default_voice).strip(),
            'response_format': 'mp3',
            'speed': float(self.settings.get('openai_speed', 1.0)),
        }
        headers = {'Content-Type': 'application/json'}
        api_key = (self.settings.get('openai_api_key') or '').strip()
        if api_key:
            headers['Authorization'] = f'Bearer {api_key}'

        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode('utf-8'),
            headers=headers,
            method='POST',
        )
        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        host = (urllib.parse.urlsplit(endpoint).hostname or '').lower()
        opener = (
            urllib.request.build_opener(urllib.request.ProxyHandler({}))
            if host in ('127.0.0.1', 'localhost', '::1')
            else urllib.request.build_opener()
        )
        try:
            with opener.open(req, timeout=180) as resp:
                data = resp.read()
        except urllib.error.HTTPError as exc:
            body = exc.read().decode('utf-8', errors='replace')
            raise TTSEngineError(f'TTS API HTTP {exc.code}: {body or exc.reason}') from exc
        except urllib.error.URLError as exc:
            raise TTSEngineError(f'Failed to connect to {endpoint}: {exc.reason}') from exc

        if not data:
            raise TTSEngineError('TTS API returned an empty audio response.')
        with open(output_path, 'wb') as fh:
            fh.write(data)
        return output_path


ENGINE_REGISTRY: dict[str, type[TTSEngine]] = {
    EdgeTTSEngine.option.engine_id: EdgeTTSEngine,
    KokoroEngine.option.engine_id: KokoroEngine,
    PiperEngine.option.engine_id: PiperEngine,
    OpenAICompatibleEngine.option.engine_id: OpenAICompatibleEngine,
}


def list_engine_options() -> list[EngineOption]:
    return [cls.option for cls in ENGINE_REGISTRY.values()]


def create_engine(engine_id: str, settings: dict | None = None) -> TTSEngine:
    cls = ENGINE_REGISTRY.get(engine_id)
    if cls is None:
        raise ValueError(f'Unknown TTS engine: {engine_id}')
    return cls(settings=settings)


def check_all_engines(settings: dict | None = None) -> list[EngineStatus]:
    return [cls(settings=settings).check_available() for cls in ENGINE_REGISTRY.values()]
