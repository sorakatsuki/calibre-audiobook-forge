"""e-Reader mount detection and sideloading file transfer helpers."""

from dataclasses import dataclass
import os
import shutil
import string
import sys


@dataclass
class DeviceInfo:
    """Represents a detected e-reader mount point."""

    device_type: str
    name: str
    mount_path: str
    target_dir: str
    notes: str


def _candidate_mount_roots() -> list[str]:
    roots: list[str] = []
    if sys.platform.startswith('win'):
        for letter in string.ascii_uppercase:
            drive = f'{letter}:\\'
            if os.path.isdir(drive):
                roots.append(drive)
    elif sys.platform == 'darwin':
        vols = '/Volumes'
        if os.path.isdir(vols):
            for entry in os.listdir(vols):
                full = os.path.join(vols, entry)
                if os.path.isdir(full):
                    roots.append(full)
    else:
        user = os.environ.get('USER', '')
        for base in ('/media', '/run/media', '/mnt'):
            if not os.path.isdir(base):
                continue
            for entry in os.listdir(base):
                full = os.path.join(base, entry)
                if os.path.isdir(full):
                    roots.append(full)
            if user:
                user_dir = os.path.join(base, user)
                if os.path.isdir(user_dir):
                    for entry in os.listdir(user_dir):
                        full = os.path.join(user_dir, entry)
                        if os.path.isdir(full):
                            roots.append(full)
    return roots


def _is_kobo_root(path: str) -> bool:
    kobo_dir = os.path.join(path, '.kobo')
    if not os.path.isdir(kobo_dir):
        return False
    return (
        os.path.isfile(os.path.join(kobo_dir, 'version'))
        or os.path.isfile(os.path.join(kobo_dir, 'KoboReader.sqlite'))
    )


def _read_kobo_label(path: str) -> str:
    ver_file = os.path.join(path, '.kobo', 'version')
    if os.path.isfile(ver_file):
        try:
            with open(ver_file, 'r', encoding='utf-8', errors='replace') as fh:
                parts = fh.read().strip().split(',')
                if len(parts) >= 3 and parts[2].strip():
                    return f'Kobo eReader (FW {parts[2].strip()})'
        except OSError:
            pass
    return 'Kobo eReader'


def detect_kobo_devices(search_roots: list[str] | None = None) -> list[DeviceInfo]:
    """Scan mounted drives (or custom search_roots) for connected Kobo devices."""
    roots = list(search_roots) if search_roots is not None else _candidate_mount_roots()
    devices: list[DeviceInfo] = []
    seen: set[str] = set()
    for root in roots:
        norm = os.path.abspath(root)
        if norm in seen or not os.path.isdir(norm):
            continue
        seen.add(norm)
        if _is_kobo_root(norm):
            devices.append(
                DeviceInfo(
                    device_type='kobo',
                    name=_read_kobo_label(norm),
                    mount_path=norm,
                    target_dir=norm,
                    notes='Copy .mp3z files directly into the Kobo root directory and pair Bluetooth first.',
                )
            )
    return devices


def copy_files_to_directory(
    file_paths: list[str],
    target_dir: str,
    overwrite: bool = True,
) -> list[str]:
    """Copy generated files or folders into target_dir and return destination paths."""
    if not target_dir or not os.path.isdir(target_dir):
        raise FileNotFoundError(f'Target directory does not exist: {target_dir}')

    copied: list[str] = []
    for src in file_paths:
        if not os.path.exists(src):
            raise FileNotFoundError(f'Source file not found: {src}')
        dest = os.path.join(target_dir, os.path.basename(src))
        if os.path.isdir(src):
            if os.path.exists(dest):
                if not overwrite:
                    continue
                shutil.rmtree(dest)
            shutil.copytree(src, dest)
        else:
            if os.path.exists(dest) and not overwrite:
                continue
            shutil.copy2(src, dest)
        copied.append(dest)
    return copied
