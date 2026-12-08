#!/usr/bin/env python3
"""Rasterize the PULSE icon.

The geometry below is the source of truth. This script rewrites
``pulse.svg`` and the PNG / ICO files from it, using only the Python
standard library. No third-party icon, font, or rasterizer is used.

    python3 assets/icon/render_icon.py

Sizes: 16, 20, 24, 32, 40, 48, 64, 256. The stroke stays at least two
device pixels so the waveform does not vanish at 16x16.
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SIZES = (16, 20, 24, 32, 40, 48, 64, 256)

# 256-space design. The tile is a dark instrument face. The line is one
# load spike, not a copied electrocardiogram trace.
TILE = (128.0, 128.0, 116.0, 116.0, 54.0)  # cx, cy, half-w, half-h, radius
RING = 16.0
# One rise and one fall. The round caps stay inside the inner edge of the
# frame, with a gap, so the line does not sit on the border. Peak and trough
# stay far enough apart that 16px does not collapse them into a plus.
WAVE = (
    (64.0, 150.0),
    (88.0, 150.0),
    (102.0, 150.0),
    (116.0, 74.0),
    (162.0, 192.0),
    (184.0, 150.0),
    (192.0, 150.0),
)
STROKE = 28.0
# Clear panel between the ink and the inner edge of the frame, in 256-space.
# Checked against the thicker 16px stroke, not only the 256 master.
FRAME_GAP = 16.0

FILL = (0x1C, 0x26, 0x22, 255)
RING_COLOR = (0x6E, 0x8B, 0x7E, 255)
PULSE = (0x8F, 0xD9, 0xC4, 255)
DARK_BG = (0x14, 0x1A, 0x17, 255)
LIGHT_BG = (0xF6, 0xF4, 0xEF, 255)


def rounded_box_sdf(x: float, y: float) -> float:
    cx, cy, half_w, half_h, radius = TILE
    qx = abs(x - cx) - half_w + radius
    qy = abs(y - cy) - half_h + radius
    outside = math.hypot(max(qx, 0.0), max(qy, 0.0))
    inside = min(max(qx, qy), 0.0)
    return outside + inside - radius


def dist_to_segment(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx = bx - ax
    dy = by - ay
    length_sq = dx * dx + dy * dy
    if length_sq <= 1e-6:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / length_sq
    t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def wave_distance(x: float, y: float) -> float:
    best = 1e9
    for (ax, ay), (bx, by) in zip(WAVE, WAVE[1:]):
        best = min(best, dist_to_segment(x, y, ax, ay, bx, by))
    return best


def sample(x: float, y: float, stroke: float) -> tuple[int, int, int, int]:
    sdf = rounded_box_sdf(x, y)
    if sdf > 0.6:
        return (0, 0, 0, 0)
    color = FILL
    if -RING < sdf <= 0.6:
        color = RING_COLOR
    # Only the inner panel. A cap that reached the ring would look cut off.
    if wave_distance(x, y) <= stroke * 0.5 and sdf < -(RING + 0.5):
        color = PULSE
    return color


def render(size: int) -> bytes:
    # Small sizes keep a stroke of at least two pixels. The 256 master uses
    # the design width; 16 uses a slightly thicker line so the spike survives.
    stroke = STROKE
    if size <= 24:
        stroke = max(STROKE, 2.0 * (256.0 / size))
    samples = 3 if size >= 64 else 4
    pixels = bytearray(size * size * 4)
    scale = 256.0 / size
    for py in range(size):
        for px in range(size):
            acc = [0, 0, 0, 0]
            for sy in range(samples):
                for sx in range(samples):
                    x = (px + (sx + 0.5) / samples) * scale
                    y = (py + (sy + 0.5) / samples) * scale
                    r, g, b, a = sample(x, y, stroke)
                    acc[0] += r
                    acc[1] += g
                    acc[2] += b
                    acc[3] += a
            n = samples * samples
            i = (py * size + px) * 4
            pixels[i] = acc[0] // n
            pixels[i + 1] = acc[1] // n
            pixels[i + 2] = acc[2] // n
            pixels[i + 3] = acc[3] // n
    return bytes(pixels)


def png_bytes(size: int, rgba: bytes) -> bytes:
    if len(rgba) != size * size * 4:
        raise SystemExit("rgba size does not match")
    raw = bytearray()
    stride = size * 4
    for y in range(size):
        raw.append(0)
        raw.extend(rgba[y * stride : (y + 1) * stride])

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def write_ico(path: Path, images: list[tuple[int, bytes]]) -> None:
    count = len(images)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    entries = bytearray()
    blobs = bytearray()
    for size, png in images:
        # A zero dimension byte means 256.
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
        blobs += png
    path.write_bytes(header + bytes(entries) + bytes(blobs))


def write_svg(path: Path) -> None:
    cx, cy, half_w, half_h, radius = TILE
    x = cx - half_w
    y = cy - half_h
    points = " ".join(f"{px:.0f},{py:.0f}" for px, py in WAVE)
    path.write_text(
        "\n".join(
            [
                '<?xml version="1.0" encoding="UTF-8"?>',
                "<!--",
                "  PULSE application icon.",
                "  Original artwork by the PULSE contributors.",
                "  License: GPL-3.0-only, the same license as the rest of this repository.",
                "  Not derived from Fluent, Segoe, or any other icon set. No font is embedded.",
                "  Regenerated by assets/icon/render_icon.py from the same geometry.",
                "-->",
                '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256" role="img" aria-label="PULSE">',
                f'  <rect x="{x:.0f}" y="{y:.0f}" width="{half_w * 2:.0f}" height="{half_h * 2:.0f}" rx="{radius:.0f}" fill="#1c2622"/>',
                f'  <rect x="{x + RING / 2:.0f}" y="{y + RING / 2:.0f}" width="{half_w * 2 - RING:.0f}" height="{half_h * 2 - RING:.0f}" rx="{max(radius - RING / 2, 0):.0f}" fill="none" stroke="#6e8b7e" stroke-width="{RING:.0f}"/>',
                f'  <polyline points="{points}" fill="none" stroke="#8fd9c4" stroke-width="{STROKE:.0f}" stroke-linecap="round" stroke-linejoin="round"/>',
                "</svg>",
                "",
            ]
        ),
        encoding="utf-8",
    )


# 3x5 digits, origin at the top-left of the glyph. Used only on the preview
# sheet so the sizes can be read without embedding a font.
DIGITS = {
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "010", "010", "010"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "111"),
}


def blit(canvas: bytearray, cw: int, src: bytes, sw: int, sh: int, dx: int, dy: int, bg: tuple[int, int, int, int]) -> None:
    for y in range(sh):
        for x in range(sw):
            si = (y * sw + x) * 4
            sr, sg, sb, sa = src[si : si + 4]
            tx = dx + x
            ty = dy + y
            if tx < 0 or ty < 0 or tx >= cw:
                continue
            di = (ty * cw + tx) * 4
            inv = 255 - sa
            canvas[di] = (sr * sa + bg[0] * inv) // 255
            canvas[di + 1] = (sg * sa + bg[1] * inv) // 255
            canvas[di + 2] = (sb * sa + bg[2] * inv) // 255
            canvas[di + 3] = 255


def draw_label(canvas: bytearray, cw: int, text: str, x: int, y: int, color: tuple[int, int, int]) -> None:
    cursor = x
    for ch in text:
        glyph = DIGITS.get(ch)
        if glyph is None:
            cursor += 4
            continue
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit != "1":
                    continue
                for sy in range(2):
                    for sx in range(2):
                        px = cursor + gx * 2 + sx
                        py = y + gy * 2 + sy
                        di = (py * cw + px) * 4
                        canvas[di : di + 3] = bytes(color)
                        canvas[di + 3] = 255
        cursor += 8


def write_preview(path: Path, rendered: dict[int, bytes]) -> None:
    shown = (256, 48, 32, 16)
    pad = 28
    gap = 36
    label_h = 22
    cell_w = [size + pad * 2 for size in shown]
    width = sum(cell_w) + gap * (len(shown) - 1) + pad * 2
    row_h = 256 + label_h + pad
    height = pad + row_h + gap + row_h + pad
    canvas_w = width
    rows = ((DARK_BG, (0xD7, 0xF3, 0xEA)), (LIGHT_BG, (0x0C, 0x6B, 0x52)))
    canvas = bytearray(canvas_w * height * 4)
    # Two full-width bands.
    band_h = row_h + pad
    for y in range(height):
        bg = DARK_BG if y < pad + row_h + gap // 2 else LIGHT_BG
        for x in range(canvas_w):
            i = (y * canvas_w + x) * 4
            canvas[i : i + 4] = bytes(bg)
    for row, (bg, ink) in enumerate(rows):
        y0 = pad + row * (row_h + gap)
        x = pad
        for size, cell in zip(shown, cell_w):
            icon = rendered[size]
            ox = x + (cell - size) // 2
            oy = y0 + (256 - size) // 2
            blit(canvas, canvas_w, icon, size, size, ox, oy, bg)
            label = str(size)
            draw_label(canvas, canvas_w, label, ox, y0 + 256 + 6, ink)
            x += cell + gap
    path.write_bytes(png_bytes_rect(canvas_w, height, bytes(canvas)))


def png_bytes_rect(width: int, height: int, rgba: bytes) -> bytes:
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        raw.extend(rgba[y * stride : (y + 1) * stride])

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )


def assert_stroke_clears_the_frame() -> None:
    """The disk of the stroke around the centerline must clear the ring."""
    # 16px uses a 2px stroke, which is wider in design space than STROKE.
    small = max(STROKE, 2.0 * (256.0 / 16.0))
    limit = -(RING + small / 2.0 + FRAME_GAP)
    samples = 48
    for (ax, ay), (bx, by) in zip(WAVE, WAVE[1:]):
        for step in range(samples + 1):
            t = step / samples
            x = ax + (bx - ax) * t
            y = ay + (by - ay) * t
            sdf = rounded_box_sdf(x, y)
            if sdf > limit:
                raise SystemExit(
                    f"waveform meets the frame at ({x:.1f}, {y:.1f}); "
                    f"sdf {sdf:.1f} is outside {limit:.1f}"
                )


def main() -> None:
    assert_stroke_clears_the_frame()
    ROOT.mkdir(parents=True, exist_ok=True)
    write_svg(ROOT / "pulse.svg")
    rendered: dict[int, bytes] = {}
    packed: list[tuple[int, bytes]] = []
    for size in SIZES:
        rgba = render(size)
        rendered[size] = rgba
        blob = png_bytes(size, rgba)
        (ROOT / f"pulse-{size}.png").write_bytes(blob)
        packed.append((size, blob))
    write_ico(ROOT / "pulse.ico", packed)
    preview = Path("/opt/cursor/artifacts/pulse-icon-preview.png")
    if preview.parent.is_dir():
        write_preview(preview, rendered)
    print(f"wrote {len(SIZES)} pngs, pulse.ico, and pulse.svg")


if __name__ == "__main__":
    main()
