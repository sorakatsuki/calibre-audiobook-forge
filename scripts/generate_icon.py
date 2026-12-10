"""Pure-Python 128x128 RGBA PNG icon generator for Audiobook Forge (no Pillow required)."""

import math
import os
import struct
import zlib


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    body = chunk_type + data
    return struct.pack('>I', len(data)) + body + struct.pack('>I', zlib.crc32(body) & 0xffffffff)


def _encode_png(width: int, height: int, rgba_rows: list[bytearray]) -> bytes:
    ihdr = struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0)
    raw = b''.join(b'\x00' + bytes(row) for row in rgba_rows)
    idat = zlib.compress(raw, level=9)
    return b'\x89PNG\r\n\x1a\n' + _png_chunk(b'IHDR', ihdr) + _png_chunk(b'IDAT', idat) + _png_chunk(b'IEND', b'')


def _blend(dst_row: bytearray, x: int, r: int, g: int, b: int, a: float):
    if a <= 0.0:
        return
    idx = x * 4
    alpha = min(1.0, max(0.0, a))
    inv = 1.0 - alpha
    dst_row[idx] = int(round(r * alpha + dst_row[idx] * inv))
    dst_row[idx + 1] = int(round(g * alpha + dst_row[idx + 1] * inv))
    dst_row[idx + 2] = int(round(b * alpha + dst_row[idx + 2] * inv))
    dst_row[idx + 3] = min(255, int(round(255 * alpha + dst_row[idx + 3] * inv)))


def generate_icon(output_path: str, size: int = 128) -> str:
    rows = [bytearray(size * 4) for _ in range(size)]
    cx = (size - 1) / 2.0
    cy = (size - 1) / 2.0

    # Rounded square teal-slate background + stylized book + warm amber headphones
    half_box = size * 0.44
    corner_r = size * 0.14

    for y in range(size):
        row = rows[y]
        for x in range(size):
            dx = abs(x - cx) - (half_box - corner_r)
            dy = abs(y - cy) - (half_box - corner_r)
            sdf = math.hypot(max(dx, 0.0), max(dy, 0.0)) + min(max(dx, dy), 0.0) - corner_r
            if sdf < 1.0:
                cov = min(1.0, max(0.0, 0.7 - sdf))
                t = y / float(size - 1)
                bg_r = int(15 + (20 - 15) * t)
                bg_g = int(118 + (83 - 118) * t)
                bg_b = int(110 + (102 - 110) * t)
                _blend(row, x, bg_r, bg_g, bg_b, cov)

            # Open book pages in lower center
            bx = (x - cx) / size
            by = (y - cy) / size
            if -0.25 <= bx <= 0.25 and 0.04 <= by <= 0.28:
                spine_dip = 0.03 * (1.0 - min(1.0, abs(bx) / 0.08))
                if by >= 0.05 + spine_dip and by <= 0.26 + spine_dip * 0.5:
                    if abs(bx) < 0.012:
                        _blend(row, x, 203, 213, 225, 0.95)
                    else:
                        _blend(row, x, 248, 250, 252, 0.96)

            # Headphone arc (amber/gold)
            arc_r = math.hypot(bx, by + 0.02)
            if by <= 0.02 and 0.20 <= arc_r <= 0.275:
                edge = min((arc_r - 0.20) * size, (0.275 - arc_r) * size)
                _blend(row, x, 245, 158, 11, min(1.0, edge))

            # Left & right earcups
            for side in (-0.24, 0.24):
                ex = abs(bx - side)
                ey = abs(by - 0.05)
                if ex <= 0.055 and ey <= 0.095:
                    _blend(row, x, 251, 191, 36, 0.98)

            # Audio waveform bars above book
            for bar_x, bar_h in ((-0.09, 0.07), (-0.03, 0.12), (0.03, 0.10), (0.09, 0.06)):
                if abs(bx - bar_x) <= 0.014 and abs(by + 0.06) <= bar_h:
                    _blend(row, x, 254, 243, 199, 0.95)

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with open(output_path, 'wb') as fh:
        fh.write(_encode_png(size, size, rows))
    return output_path


if __name__ == '__main__':
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.join(root, 'plugin', 'images', 'icon.png')
    generate_icon(out)
    print(f'Generated icon: {out} ({os.path.getsize(out)} bytes)')
