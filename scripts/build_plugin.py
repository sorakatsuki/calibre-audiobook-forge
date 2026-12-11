"""Build the distributable Calibre plugin ZIP archive (`dist/AudiobookForge.zip`)."""

import argparse
import ast
import os
import re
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


def read_plugin_version(init_path: str | None = None) -> tuple[int, int, int]:
    """Parse ``version = (major, minor, patch)`` from plugin/__init__.py via AST."""
    path = init_path or os.path.join(PLUGIN_DIR, '__init__.py')
    with open(path, 'r', encoding='utf-8') as fh:
        tree = ast.parse(fh.read(), filename=path)

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == 'version':
                    val = ast.literal_eval(node.value)
                    if isinstance(val, tuple) and len(val) == 3 and all(isinstance(x, int) for x in val):
                        return val
    raise ValueError(f'Could not find a 3-integer `version` tuple in {path}')


def validate_tag_version(tag: str, init_path: str | None = None) -> tuple[int, int, int]:
    """Verify a release tag (e.g. v1.0.0 or v1.0.0-rc.1) matches plugin/__init__.py."""
    cleaned = (tag or '').strip()
    if not cleaned:
        raise ValueError('Release tag cannot be empty.')
    if cleaned.startswith(('v', 'V')):
        cleaned = cleaned[1:]
    core = cleaned.split('-', 1)[0].split('+', 1)[0]
    match = re.fullmatch(r'(\d+)\.(\d+)\.(\d+)', core)
    if not match:
        raise ValueError(f'Invalid semantic version tag "{tag}"; expected format vX.Y.Z')
    tag_ver = tuple(int(p) for p in match.groups())
    plugin_ver = read_plugin_version(init_path)
    if tag_ver != plugin_ver:
        raise ValueError(
            f'Release tag version {tag_ver} ({tag}) does not match '
            f'plugin/__init__.py version {plugin_ver}.'
        )
    return plugin_ver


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


def main(argv=None):
    parser = argparse.ArgumentParser(description='Build Audiobook Forge Calibre plugin ZIP.')
    parser.add_argument(
        '--output',
        default=OUT_ZIP,
        help=f'Output ZIP path (default: {OUT_ZIP})',
    )
    parser.add_argument(
        '--check-version',
        default='',
        help='Optional release tag (e.g. v1.0.0) to validate against plugin/__init__.py.',
    )
    args = parser.parse_args(argv)

    if args.check_version:
        ver = validate_tag_version(args.check_version)
        print(f'Verified tag {args.check_version} matches plugin version {".".join(map(str, ver))}')

    built = build_plugin(out_zip=args.output)
    print(f'BUILT_PLUGIN_ZIP: {built} ({os.path.getsize(built)} bytes)')


if __name__ == '__main__':
    main()
