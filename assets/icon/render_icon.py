#!/usr/bin/env python3
"""Rasterize the PULSE icon.

The geometry below is the source of truth. This script rewrites
``pulse.svg`` and the PNG / ICO files from it, using only the Python
standard library. No third-party icon, font, or rasterizer is used.

    python3 assets/icon/render_icon.py

The mark follows a design the owner chose. That design was produced by
an image generator at the owner's request, then redrawn here as vectors.
Sizes: 16, 20, 24, 32, 40, 48, 64, 256. At 32px and below the dot grid
is reduced and the line keeps a bump, a peak, and a dip. The stroke
stays at least two device pixels.
"""

from __future__ import annotations

import math
import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SIZES = (16, 20, 24, 32, 40, 48, 64, 256)

# Rounded tile. The outside of this shape stays transparent. There is no
# cast shadow outside the tile, so a light taskbar does not pick up a halo.
TILE = (128.0, 128.0, 120.0, 120.0, 58.0)  # cx, cy, half, half, radius
# Full heartbeat: flat, small bump, tall peak, deep dip, small bump, flat.
WAVE = (
    (46.0, 118.0),
    (68.0, 118.0),
    (78.0, 108.0),
    (86.0, 104.0),
    (94.0, 112.0),
    (106.0, 118.0),
    (118.0, 118.0),
    (128.0, 64.0),
    (136.0, 34.0),
    (144.0, 68.0),
    (156.0, 132.0),
    (166.0, 170.0),
    (178.0, 128.0),
    (190.0, 118.0),
    (200.0, 108.0),
    (208.0, 104.0),
    (218.0, 114.0),
    (230.0, 118.0),
)
# 32px and below. One bump, then the peak, then the dip. The bump is tall
# enough that a 2px stroke does not swallow it.
WAVE_SMALL = (
    (44.0, 126.0),
    (62.0, 126.0),
    (78.0, 78.0),
    (96.0, 126.0),
    (114.0, 126.0),
    (132.0, 44.0),
    (170.0, 184.0),
    (204.0, 126.0),
)
STROKE = 14.0

TILE_LIGHT = (0x3A, 0x48, 0x42)
TILE_DARK = (0x1C, 0x26, 0x22)
TILE_GLOSS = (0xC5, 0xD2, 0xCC)
LINE = (0x8F, 0xD9, 0xC4)
LINE_LIT = (0xE7, 0xFB, 0xF4)
LINE_SHADE = (0x5A, 0xA8, 0x92)
DOT = (0x4F, 0x7A, 0x6A)
DOT_LIT = (0x6C, 0x98, 0x86)
DOT_SHADE = (0x3A, 0x5C, 0x50)
DARK_BG = (0x14, 0x1A, 0x17, 255)
LIGHT_BG = (0xF6, 0xF4, 0xEF, 255)


def rounded_box_sdf(x: float, y: float) -> float:
    cx, cy, half_w, half_h, radius = TILE
    qx = abs(x - cx) - half_w + radius
    qy = abs(y - cy) - half_h + radius
    outside = math.hypot(max(qx, 0.0), max(qy, 0.0))
    inside = min(max(qx, qy), 0.0)
    return outside + inside - radius


def mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    if t < 0.0:
        t = 0.0
    elif t > 1.0:
        t = 1.0
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


def closest_point(x: float, y: float, wave: tuple[tuple[float, float], ...]) -> tuple[float, float, float]:
    best = 1e9
    bx = x
    by = y
    for (ax, ay), (cx, cy) in zip(wave, wave[1:]):
        dx = cx - ax
        dy = cy - ay
        length_sq = dx * dx + dy * dy
        if length_sq <= 1e-6:
            t = 0.0
        else:
            t = ((x - ax) * dx + (y - ay) * dy) / length_sq
            if t < 0.0:
                t = 0.0
            elif t > 1.0:
                t = 1.0
        px = ax + t * dx
        py = ay + t * dy
        dist = math.hypot(x - px, y - py)
        if dist < best:
            best = dist
            bx = px
            by = py
    return best, bx, by


def wave_for(size: int) -> tuple[tuple[float, float], ...]:
    if size <= 32:
        return WAVE_SMALL
    return WAVE


def stroke_for(size: int) -> float:
    # 32px and below keep a 2px stroke. The 256 master uses the design width.
    if size <= 32:
        return max(STROKE, 2.0 * (256.0 / size))
    return STROKE


def dots_for(size: int) -> list[tuple[float, float, float]]:
    """Return (x, y, radius) in 256-space. Small sizes drop most of the grid."""
    if size <= 20:
        return []
    if size <= 32:
        cols, rows, radius = 3, 2, 1.5 * (256.0 / size)
        x0, x1, y0, y1 = 78.0, 178.0, 158.0, 196.0
    elif size < 48:
        cols, rows, radius = 5, 3, 1.4 * (256.0 / size)
        x0, x1, y0, y1 = 58.0, 198.0, 150.0, 206.0
    else:
        cols, rows, radius = 9, 4, 4.6
        x0, x1, y0, y1 = 50.0, 206.0, 148.0, 214.0
    dots: list[tuple[float, float, float]] = []
    for row in range(rows):
        y = y0 if rows == 1 else y0 + (y1 - y0) * row / (rows - 1)
        for col in range(cols):
            x = x0 if cols == 1 else x0 + (x1 - x0) * col / (cols - 1)
            dots.append((x, y, radius))
    return dots


def tile_color(x: float, y: float) -> tuple[int, int, int]:
    nx = (x - (TILE[0] - TILE[2])) / (TILE[2] * 2)
    ny = (y - (TILE[1] - TILE[3])) / (TILE[3] * 2)
    base = mix(TILE_LIGHT, TILE_DARK, nx * 0.32 + ny * 0.78)
    gloss = math.hypot(nx - 0.22, ny - 0.14) / 0.46
    if gloss < 1.0:
        base = mix(base, TILE_GLOSS, (1.0 - gloss) ** 2 * 0.28)
    # A thin lighter rim along the top, the same idea as the reference highlight.
    return base


def sample(x: float, y: float, wave: tuple[tuple[float, float], ...], stroke: float, dots: list[tuple[float, float, float]]) -> tuple[int, int, int, int]:
    sdf = rounded_box_sdf(x, y)
    if sdf > 0.55:
        return (0, 0, 0, 0)
    color = tile_color(x, y)
    if -2.2 < sdf <= 0.55 and y < 118.0:
        color = mix(color, TILE_GLOSS, 0.22 * (1.0 - (sdf + 2.2) / 2.75))
    for dx, dy, radius in dots:
        dist = math.hypot(x - dx, y - dy)
        if dist <= radius and sdf < -3.0:
            t = 0.0 if radius < 0.1 else (y - dy) / radius
            if t < 0.0:
                color = mix(DOT, DOT_LIT, -t)
            else:
                color = mix(DOT, DOT_SHADE, t)
            break
    dist, _cx, cy = closest_point(x, y, wave)
    half = stroke * 0.5
    if dist < half and sdf < -2.0:
        # Above the centerline catches the light. Below it is the shade.
        lit = (cy - y) / half
        if lit > 0.0:
            rgb = mix(LINE, LINE_LIT, min(lit, 1.0) * 0.8)
        else:
            rgb = mix(LINE, LINE_SHADE, min(-lit, 1.0) * 0.75)
        return (*rgb, 255)
    if half <= dist < half + 3.2 and y > cy and sdf < -2.0:
        strength = 1.0 - (dist - half) / 3.2
        color = mix(color, (0x10, 0x16, 0x14), strength * 0.45)
    return (*color, 255)


def render(size: int) -> bytes:
    wave = wave_for(size)
    stroke = stroke_for(size)
    dots = dots_for(size)
    samples = 3 if size >= 48 else 4
    pixels = bytearray(size * size * 4)
    scale = 256.0 / size
    for py in range(size):
        for px in range(size):
            acc = [0, 0, 0, 0]
            for sy in range(samples):
                for sx in range(samples):
                    x = (px + (sx + 0.5) / samples) * scale
                    y = (py + (sy + 0.5) / samples) * scale
                    r, g, b, a = sample(x, y, wave, stroke, dots)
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


def png_chunk(tag: bytes, data: bytes) -> bytes:
    return (
        struct.pack(">I", len(data))
        + tag
        + data
        + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    )


def png_bytes(width: int, height: int, rgba: bytes) -> bytes:
    if len(rgba) != width * height * 4:
        raise SystemExit("rgba size does not match")
    raw = bytearray()
    stride = width * 4
    for y in range(height):
        raw.append(0)
        raw.extend(rgba[y * stride : (y + 1) * stride])
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + png_chunk(b"IHDR", ihdr) + png_chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + png_chunk(b"IEND", b"")


def write_ico(path: Path, images: list[tuple[int, bytes]]) -> None:
    count = len(images)
    header = struct.pack("<HHH", 0, 1, count)
    offset = 6 + 16 * count
    entries = bytearray()
    blobs = bytearray()
    for size, png in images:
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset)
        offset += len(png)
        blobs += png
    path.write_bytes(header + bytes(entries) + bytes(blobs))


def write_svg(path: Path) -> None:
    cx, cy, half_w, half_h, radius = TILE
    x = cx - half_w
    y = cy - half_h
    side = half_w * 2
    points = " ".join(f"{px:.1f},{py:.1f}" for px, py in WAVE)
    dots = "\n".join(
        f'  <circle cx="{dx:.1f}" cy="{dy:.1f}" r="{radius:.1f}" fill="#4f7a6a"/>'
        for dx, dy, radius in dots_for(256)
    )
    path.write_text(
        "\n".join(
            [
                '<?xml version="1.0" encoding="UTF-8"?>',
                "<!--",
                "  PULSE application icon.",
                "  The owner asked an image generator for a design and chose this one.",
                "  PULSE contributors then hand-vectorised it. It is not a third-party mark.",
                "  License: GPL-3.0-only, the same license as the rest of this repository.",
                "  Not derived from Fluent, Segoe, or any other icon set. No font is embedded.",
                "  Regenerated by assets/icon/render_icon.py from the same geometry.",
                "-->",
                '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256" role="img" aria-label="PULSE">',
                "  <defs>",
                '    <linearGradient id="tile" x1="0" y1="0" x2="1" y2="1">',
                '      <stop offset="0" stop-color="#3a4842"/>',
                '      <stop offset="0.45" stop-color="#2a3330"/>',
                '      <stop offset="1" stop-color="#1c2622"/>',
                "    </linearGradient>",
                '    <radialGradient id="gloss" cx="0.22" cy="0.14" r="0.48">',
                '      <stop offset="0" stop-color="#c5d2cc" stop-opacity="0.34"/>',
                '      <stop offset="1" stop-color="#c5d2cc" stop-opacity="0"/>',
                "    </radialGradient>",
                '    <linearGradient id="line" x1="0" y1="0" x2="0" y2="1">',
                '      <stop offset="0" stop-color="#e7fbf4"/>',
                '      <stop offset="0.42" stop-color="#8fd9c4"/>',
                '      <stop offset="1" stop-color="#5aa892"/>',
                "    </linearGradient>",
                "  </defs>",
                f'  <rect x="{x:.0f}" y="{y:.0f}" width="{side:.0f}" height="{side:.0f}" rx="{radius:.0f}" fill="url(#tile)"/>',
                f'  <rect x="{x:.0f}" y="{y:.0f}" width="{side:.0f}" height="{side:.0f}" rx="{radius:.0f}" fill="url(#gloss)"/>',
                dots,
                f'  <polyline points="{points}" fill="none" stroke="#1a2420" stroke-opacity="0.28" stroke-width="{STROKE + 1:.0f}" stroke-linecap="round" stroke-linejoin="round" transform="translate(0,1.6)"/>',
                f'  <polyline points="{points}" fill="none" stroke="url(#line)" stroke-width="{STROKE:.0f}" stroke-linecap="round" stroke-linejoin="miter" stroke-miterlimit="2.4"/>',
                "</svg>",
                "",
            ]
        ),
        encoding="utf-8",
    )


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
    canvas = bytearray(width * height * 4)
    for y in range(height):
        bg = DARK_BG if y < pad + row_h + gap // 2 else LIGHT_BG
        for x in range(width):
            i = (y * width + x) * 4
            canvas[i : i + 4] = bytes(bg)
    rows = ((DARK_BG, (0xD7, 0xF3, 0xEA)), (LIGHT_BG, (0x0C, 0x6B, 0x52)))
    for row, (bg, ink) in enumerate(rows):
        y0 = pad + row * (row_h + gap)
        x = pad
        for size, cell in zip(shown, cell_w):
            icon = rendered[size]
            ox = x + (cell - size) // 2
            oy = y0 + (256 - size) // 2
            blit(canvas, width, icon, size, size, ox, oy, bg)
            draw_label(canvas, width, str(size), ox, y0 + 256 + 6, ink)
            x += cell + gap
    path.write_bytes(png_bytes(width, height, bytes(canvas)))


def assert_wave_stays_inside() -> None:
    for size, wave in ((256, WAVE), (16, WAVE_SMALL)):
        stroke = stroke_for(size)
        limit = -(stroke * 0.5 + 4.0)
        for (ax, ay), (bx, by) in zip(wave, wave[1:]):
            for step in range(32):
                t = step / 31
                x = ax + (bx - ax) * t
                y = ay + (by - ay) * t
                sdf = rounded_box_sdf(x, y)
                if sdf > limit:
                    raise SystemExit(
                        f"{size}px waveform meets the tile edge at ({x:.1f}, {y:.1f}); sdf {sdf:.1f}"
                    )


def main() -> None:
    assert_wave_stays_inside()
    ROOT.mkdir(parents=True, exist_ok=True)
    write_svg(ROOT / "pulse.svg")
    rendered: dict[int, bytes] = {}
    packed: list[tuple[int, bytes]] = []
    for size in SIZES:
        rgba = render(size)
        rendered[size] = rgba
        blob = png_bytes(size, size, rgba)
        (ROOT / f"pulse-{size}.png").write_bytes(blob)
        packed.append((size, blob))
    write_ico(ROOT / "pulse.ico", packed)
    preview = Path("/opt/cursor/artifacts/pulse-icon-preview.png")
    if preview.parent.is_dir():
        write_preview(preview, rendered)
    print(f"wrote {len(SIZES)} pngs, pulse.ico, and pulse.svg")


if __name__ == "__main__":
    main()
