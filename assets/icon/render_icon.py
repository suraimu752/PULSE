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
# Full heartbeat, traced from the chosen design and centered on the tile.
# Straight left flat, one shallow bump, a short flat, a sharp peak with
# headroom, a dip that crosses the dot grid, one shallow bump, a straight
# right flat. Both ends stay clear of the tile edge.
WAVE = (
    (46.0, 134.0),
    (76.0, 134.0),
    (88.0, 118.0),
    (100.0, 134.0),
    (114.0, 134.0),
    (128.0, 76.0),
    (156.0, 172.0),
    (168.0, 134.0),
    (176.0, 118.0),
    (186.0, 134.0),
    (212.0, 134.0),
)
# 32px and below. Same order of events, with the bump and the peak tall
# enough that a 2px stroke does not swallow them.
WAVE_SMALL = (
    (52.0, 134.0),
    (80.0, 134.0),
    (98.0, 96.0),
    (116.0, 134.0),
    (132.0, 134.0),
    (150.0, 78.0),
    (186.0, 184.0),
    (208.0, 134.0),
)
STROKE = 13.0

# Neutral charcoal, not the earlier green tile. Top-left highlight is TILE_GLOSS.
TILE_LIGHT = (0x23, 0x28, 0x2A)
TILE_DARK = (0x1B, 0x1F, 0x21)
TILE_GLOSS = (0x8A, 0x90, 0x94)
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
        x0, x1, y0, y1 = 100.0, 164.0, 156.0, 184.0
    elif size < 48:
        cols, rows, radius = 5, 3, 1.4 * (256.0 / size)
        x0, x1, y0, y1 = 82.0, 176.0, 150.0, 190.0
    else:
        # Centered under the waveform. The dip crosses the upper rows.
        cols, rows, radius = 9, 4, 4.1
        x0, x1, y0, y1 = 67.0, 187.0, 148.0, 193.0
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
    gloss = math.hypot(nx - 0.18, ny - 0.12) / 0.42
    if gloss < 1.0:
        base = mix(base, TILE_GLOSS, (1.0 - gloss) ** 2 * 0.55)
    return base


def line_rgb(y: float, cy: float, half: float) -> tuple[int, int, int]:
    lit = (cy - y) / half if half else 0.0
    if lit > 0.0:
        return mix(LINE, LINE_LIT, min(lit, 1.0) * 0.8)
    return mix(LINE, LINE_SHADE, min(-lit, 1.0) * 0.75)


def miter_tips(
    wave: tuple[tuple[float, float], ...], stroke: float
) -> tuple[set[int], list[tuple]]:
    """Sharp corners only (the peak and the dip). Shallow bumps stay round.

    Each tip is (vertex, side_a, side_b, tan_a, tan_b, center, radius).
    The triangles stop at the tangent points. A circle there rounds the
    apex without leaving a knob on a narrower neck.
    """
    half = stroke * 0.5
    sharp: set[int] = set()
    tips = []
    for i in range(1, len(wave) - 1):
        ax, ay = wave[i - 1]
        bx, by = wave[i]
        cx, cy = wave[i + 1]
        v1x, v1y = bx - ax, by - ay
        v2x, v2y = cx - bx, cy - by
        l1 = math.hypot(v1x, v1y)
        l2 = math.hypot(v2x, v2y)
        if l1 < 1.0 or l2 < 1.0:
            continue
        u1x, u1y = v1x / l1, v1y / l1
        u2x, u2y = v2x / l2, v2y / l2
        if u1x * u2x + u1y * u2y > -0.7:
            continue
        cross = u1x * u2y - u1y * u2x
        n1x, n1y = -u1y, u1x
        n2x, n2y = -u2y, u2x
        # Positive cross is a left turn in this y-down plane. The sharp
        # tip (peak up, dip down) is the other side of that turn.
        if cross > 0.0:
            n1x, n1y = -n1x, -n1y
            n2x, n2y = -n2x, -n2y
        mx, my = n1x + n2x, n1y + n2y
        ml = math.hypot(mx, my)
        if ml < 0.2:
            continue
        mx /= ml
        my /= ml
        # Where the two outer edges meet.
        ox, oy = bx + n1x * half, by + n1y * half
        px, py = bx + n2x * half, by + n2y * half
        denom = u1x * u2y - u1y * u2x
        if abs(denom) < 1e-4:
            continue
        along = ((px - ox) * u2y - (py - oy) * u2x) / denom
        tip_x = ox + along * u1x
        tip_y = oy + along * u1y
        if (tip_x - bx) * mx + (tip_y - by) * my < 0.0:
            continue
        span = math.hypot(tip_x - bx, tip_y - by)
        if span < 1.0 or span > half * 8.0:
            continue
        # Circle tangent to both outer edges, a few pixels in from the point.
        fillet = max(3.4, half * 0.5)
        toward_x = (bx - tip_x) / span
        toward_y = (by - tip_y) / span
        edge_x, edge_y = ox - tip_x, oy - tip_y
        edge_len = math.hypot(edge_x, edge_y) or 1.0

        def gap_at(dist_from_tip: float) -> float:
            qx = tip_x + toward_x * dist_from_tip
            qy = tip_y + toward_y * dist_from_tip
            return abs((qx - tip_x) * edge_y - (qy - tip_y) * edge_x) / edge_len

        lo, hi = 0.0, span
        for _ in range(18):
            mid = (lo + hi) * 0.5
            if gap_at(mid) < fillet:
                lo = mid
            else:
                hi = mid
        center = (tip_x + toward_x * hi, tip_y + toward_y * hi)
        front = (center[0] - toward_x * fillet, center[1] - toward_y * fillet)
        while rounded_box_sdf(*front) > -3.0 and hi > 1.0:
            hi = max(1.0, hi - 1.0)
            center = (tip_x + toward_x * hi, tip_y + toward_y * hi)
            front = (center[0] - toward_x * fillet, center[1] - toward_y * fillet)
        # Tangent points: project the center onto each outer edge.
        def project(ax0: float, ay0: float, bx0: float, by0: float) -> tuple[float, float]:
            ex, ey = bx0 - ax0, by0 - ay0
            el2 = ex * ex + ey * ey or 1.0
            t = ((center[0] - ax0) * ex + (center[1] - ay0) * ey) / el2
            return (ax0 + t * ex, ay0 + t * ey)

        tan_a = project(ox, oy, tip_x, tip_y)
        tan_b = project(px, py, tip_x, tip_y)
        sharp.add(i)
        tips.append(((bx, by), (ox, oy), (px, py), tan_a, tan_b, center, fillet))
    return sharp, tips


def in_triangle(x: float, y: float, a: tuple[float, float], b: tuple[float, float], c: tuple[float, float]) -> bool:
    def cross(px: float, py: float, qx: float, qy: float, rx: float, ry: float) -> float:
        return (qx - px) * (ry - py) - (qy - py) * (rx - px)

    c1 = cross(a[0], a[1], b[0], b[1], x, y)
    c2 = cross(b[0], b[1], c[0], c[1], x, y)
    c3 = cross(c[0], c[1], a[0], a[1], x, y)
    return (c1 >= 0.0 and c2 >= 0.0 and c3 >= 0.0) or (c1 <= 0.0 and c2 <= 0.0 and c3 <= 0.0)


def stroke_distance(x: float, y: float, wave: tuple[tuple[float, float], ...]) -> tuple[float, float]:
    """Distance to the stroke centerline, with round caps."""
    best = 1e9
    best_y = y
    for (ax, ay), (cx, cy) in zip(wave, wave[1:]):
        dx = cx - ax
        dy = cy - ay
        length_sq = dx * dx + dy * dy
        if length_sq <= 1e-6:
            continue
        t = ((x - ax) * dx + (y - ay) * dy) / length_sq
        # The round disk at a sharp corner sits inside the miter triangles.
        if t < 0.0:
            t = 0.0
        elif t > 1.0:
            t = 1.0
        px = ax + t * dx
        py = ay + t * dy
        dist = math.hypot(x - px, y - py)
        if dist < best:
            best = dist
            best_y = py
    return best, best_y


def sample(
    x: float,
    y: float,
    wave: tuple[tuple[float, float], ...],
    stroke: float,
    dots: list[tuple[float, float, float]],
    tips: list[tuple],
) -> tuple[int, int, int, int]:
    sdf = rounded_box_sdf(x, y)
    if sdf > 0.55:
        return (0, 0, 0, 0)
    color = tile_color(x, y)
    for dx, dy, radius in dots:
        dist = math.hypot(x - dx, y - dy)
        if dist <= radius and sdf < -3.0:
            t = 0.0 if radius < 0.1 else (y - dy) / radius
            if t < 0.0:
                color = mix(DOT, DOT_LIT, -t)
            else:
                color = mix(DOT, DOT_SHADE, t)
            break
    dist, cy = stroke_distance(x, y, wave)
    half = stroke * 0.5
    if sdf < -2.0:
        on_line = dist < half
        if not on_line:
            for vertex, side_a, side_b, tan_a, tan_b, center, radius in tips:
                if (
                    in_triangle(x, y, vertex, side_a, tan_a)
                    or in_triangle(x, y, vertex, side_b, tan_b)
                    or in_triangle(x, y, vertex, tan_a, tan_b)
                    or math.hypot(x - center[0], y - center[1]) < radius
                ):
                    on_line = True
                    cy = vertex[1]
                    break
        if on_line:
            return (*line_rgb(y, cy, half), 255)
    if half <= dist < half + 3.2 and y > cy and sdf < -2.0:
        strength = 1.0 - (dist - half) / 3.2
        color = mix(color, (0x0C, 0x0E, 0x10), strength * 0.4)
    return (*color, 255)


def render(size: int) -> bytes:
    wave = wave_for(size)
    stroke = stroke_for(size)
    dots = dots_for(size)
    _sharp, tips = miter_tips(wave, stroke)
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
                    r, g, b, a = sample(x, y, wave, stroke, dots, tips)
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
                '      <stop offset="0" stop-color="#3a4044"/>',
                '      <stop offset="0.42" stop-color="#23282a"/>',
                '      <stop offset="1" stop-color="#1b1f21"/>',
                "    </linearGradient>",
                '    <radialGradient id="gloss" cx="0.18" cy="0.12" r="0.42">',
                '      <stop offset="0" stop-color="#c5c9cc" stop-opacity="0.32"/>',
                '      <stop offset="1" stop-color="#c5c9cc" stop-opacity="0"/>',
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
                f'  <polyline points="{points}" fill="none" stroke="#121416" stroke-opacity="0.28" stroke-width="{STROKE + 1:.0f}" stroke-linecap="round" stroke-linejoin="round" transform="translate(0,1.6)"/>',
                f'  <polyline points="{points}" fill="none" stroke="url(#line)" stroke-width="{STROKE:.0f}" stroke-linecap="round" stroke-linejoin="miter" stroke-miterlimit="3.2"/>',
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
