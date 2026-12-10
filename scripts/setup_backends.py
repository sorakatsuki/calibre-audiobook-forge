"""Cross-platform helper to create an external Python venv for TTS backends."""

import argparse
import os
import subprocess
import sys
import venv


ENGINE_PACKAGES = {
    'edge': ['edge-tts'],
    'kokoro': ['kokoro-onnx', 'soundfile'],
    'piper': ['piper-tts'],
}


def venv_python_path(venv_dir: str) -> str:
    if sys.platform.startswith('win'):
        return os.path.join(venv_dir, 'Scripts', 'python.exe')
    return os.path.join(venv_dir, 'bin', 'python')


def main(argv=None):
    default_venv = os.path.join(os.path.expanduser('~'), '.audiobook-forge-venv')
    parser = argparse.ArgumentParser(
        description='Install external TTS Python dependencies for Audiobook Forge.',
    )
    parser.add_argument(
        '--engine',
        choices=('edge', 'kokoro', 'piper', 'all'),
        default='edge',
        help='Which TTS backend packages to install (default: edge).',
    )
    parser.add_argument(
        '--venv',
        default=default_venv,
        help=f'Virtual environment path (default: {default_venv}).',
    )
    args = parser.parse_args(argv)

    venv_dir = os.path.abspath(os.path.expanduser(args.venv))
    if not os.path.exists(venv_dir):
        print(f'Creating virtual environment at: {venv_dir}')
        venv.create(venv_dir, with_pip=True)

    py = venv_python_path(venv_dir)
    if not os.path.isfile(py):
        raise RuntimeError(f'Python executable not found inside venv: {py}')

    if args.engine == 'all':
        pkgs = sorted({p for lst in ENGINE_PACKAGES.values() for p in lst})
    else:
        pkgs = ENGINE_PACKAGES[args.engine]

    print(f'Installing packages: {", ".join(pkgs)}')
    subprocess.check_call([py, '-m', 'pip', 'install', '--upgrade', 'pip'])
    subprocess.check_call([py, '-m', 'pip', 'install', *pkgs])

    print('\nSetup complete!')
    print('Paste this path into Calibre -> Preferences -> Plugins -> Audiobook Forge -> External Python:')
    print(f'  {py}')
    if args.engine in ('kokoro', 'all'):
        print(
            '\nFor kokoro-onnx, also download kokoro-v1.0.onnx and voices-v1.0.bin into '
            '~/.audiobook-forge-models/kokoro/ (or set their paths in plugin settings).'
        )


if __name__ == '__main__':
    main()
