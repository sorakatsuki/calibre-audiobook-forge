"""Build the distributable Calibre plugin ZIP archive (`dist/AudiobookForge.zip`)."""

import os
import zipfile


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN_DIR = os.path.join(ROOT, 'plugin')
OUT_ZIP = os.path.join(ROOT, 'dist', 'AudiobookForge.zip')

INCLUDE_FILES = [
    '__init__.py',
    'config.py',
    'device_transfer.py',
    'dialogs.py',
    'epub_parser.py',
    'packager.py',
    'pipeline.py',
    'tts_engines.py',
    'ui.py',
    'worker_kokoro.py',
    'plugin-import-name-audiobook_forge.txt',
    os.path.join('images', 'icon.png'),
]


def build_plugin(out_zip: str = OUT_ZIP) -> str:
    os.makedirs(os.path.dirname(os.path.abspath(out_zip)), exist_ok=True)
    with zipfile.ZipFile(out_zip, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for rel in INCLUDE_FILES:
            src = os.path.join(PLUGIN_DIR, rel)
            if not os.path.exists(src):
                raise FileNotFoundError(f'Missing required plugin file: {src}')
            arcname = rel.replace('\\', '/')
            zf.write(src, arcname=arcname)
    return out_zip


if __name__ == '__main__':
    built = build_plugin()
    print(f'BUILT_PLUGIN_ZIP: {built} ({os.path.getsize(built)} bytes)')
