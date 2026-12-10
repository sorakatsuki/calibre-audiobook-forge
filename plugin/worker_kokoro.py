"""Standalone external Python CLI worker for Kokoro TTS synthesis.

Executed outside Calibre's bundled Python environment via the user's configured
Python interpreter (which has ``kokoro-onnx`` or ``kokoro`` installed).
"""

import argparse
import os
import sys


def _find_default_onnx_files():
    """Search common cache directories for Kokoro ONNX model and voice files."""
    candidates = [
        os.path.join(os.path.expanduser('~'), '.audiobook-forge-models', 'kokoro'),
        os.path.join(os.path.expanduser('~'), '.cache', 'kokoro-onnx'),
        os.path.join(os.path.expanduser('~'), '.cache', 'kokoro'),
        os.getcwd(),
    ]
    model_names = ('kokoro-v1.0.onnx', 'kokoro-v0_19.onnx', 'kokoro.onnx')
    voices_names = ('voices-v1.0.bin', 'voices.bin', 'voices.json')

    for directory in candidates:
        if not os.path.isdir(directory):
            continue
        model_path = next(
            (os.path.join(directory, m) for m in model_names if os.path.isfile(os.path.join(directory, m))),
            '',
        )
        voices_path = next(
            (os.path.join(directory, v) for v in voices_names if os.path.isfile(os.path.join(directory, v))),
            '',
        )
        if model_path and voices_path:
            return model_path, voices_path
    return '', ''


def _synthesize_with_kokoro_onnx(text, output_path, voice, speed, lang, model_path, voices_path):
    from kokoro_onnx import Kokoro
    import soundfile as sf

    if not model_path or not voices_path:
        def_model, def_voices = _find_default_onnx_files()
        model_path = model_path or def_model
        voices_path = voices_path or def_voices

    if not model_path or not os.path.isfile(model_path):
        raise FileNotFoundError(
            'Kokoro ONNX model file not found. Download kokoro-v1.0.onnx and voices-v1.0.bin '
            'and configure their paths in Audiobook Forge settings (or run scripts/setup_backends.py).'
        )
    if not voices_path or not os.path.isfile(voices_path):
        raise FileNotFoundError(
            'Kokoro voices file not found. Download voices-v1.0.bin and configure its path '
            'in Audiobook Forge settings.'
        )

    kokoro = Kokoro(model_path, voices_path)
    samples, sample_rate = kokoro.create(text, voice=voice, speed=speed, lang=lang)
    sf.write(output_path, samples, sample_rate)


def _synthesize_with_kokoro_pt(text, output_path, voice, speed, lang, use_cuda):
    from kokoro import KPipeline
    import numpy as np
    import soundfile as sf

    lang_code = (lang or 'a')[0].lower()
    if lang_code == 'e':
        lang_code = 'b' if voice.startswith('b') else 'a'
    device = 'cuda' if use_cuda else 'cpu'
    pipeline = KPipeline(lang_code=lang_code, device=device)
    audio_parts = []
    for _, _, audio in pipeline(text, voice=voice, speed=speed):
        audio_parts.append(audio)
    if not audio_parts:
        raise RuntimeError('Kokoro pipeline produced no audio samples.')
    combined = np.concatenate(audio_parts)
    sf.write(output_path, combined, 24000)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Audiobook Forge Kokoro TTS worker')
    parser.add_argument('--text-file', required=True, help='UTF-8 text file to synthesize')
    parser.add_argument('--output', required=True, help='Output WAV path')
    parser.add_argument('--voice', default='af_heart', help='Kokoro voice name')
    parser.add_argument('--speed', type=float, default=1.0, help='Speech rate multiplier')
    parser.add_argument('--lang', default='en-us', help='Language code (e.g. en-us, en-gb)')
    parser.add_argument('--cuda', action='store_true', help='Use CUDA if PyTorch Kokoro is used')
    parser.add_argument('--model-path', default='', help='Path to kokoro ONNX model')
    parser.add_argument('--voices-path', default='', help='Path to kokoro voices bin/json')
    args = parser.parse_args(argv)

    with open(args.text_file, 'r', encoding='utf-8') as fh:
        text = fh.read().strip()
    if not text:
        raise ValueError('Input text file is empty.')

    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)

    try:
        import kokoro_onnx  # noqa: F401
        has_onnx = True
    except ImportError:
        has_onnx = False

    if has_onnx:
        _synthesize_with_kokoro_onnx(
            text, args.output, args.voice, args.speed, args.lang, args.model_path, args.voices_path
        )
        return 0

    try:
        import kokoro  # noqa: F401
        has_pt = True
    except ImportError:
        has_pt = False

    if has_pt:
        _synthesize_with_kokoro_pt(text, args.output, args.voice, args.speed, args.lang, args.cuda)
        return 0

    sys.stderr.write(
        'Neither `kokoro-onnx` nor `kokoro` is installed in this Python environment.\n'
        'Install one with:\n'
        '  pip install kokoro-onnx soundfile\n'
        'or run: python scripts/setup_backends.py --engine kokoro\n'
    )
    return 2


if __name__ == '__main__':
    sys.exit(main())
