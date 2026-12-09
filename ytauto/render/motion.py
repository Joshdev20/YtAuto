"""Easing curves, character/word reveals and slow camera drift.

Every scene animates through these helpers so entrances share one rhythm:
fast, slightly overshooting pops for text, softer slides for panels, and a
perpetual background push-in so nothing sits perfectly still.
"""

from __future__ import annotations

import math
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .draw import rgba


def clamp01(value: float) -> float:
    return 0.0 if value < 0.0 else 1.0 if value > 1.0 else value


def out_cubic(value: float) -> float:
    value = clamp01(value)
    return 1.0 - (1.0 - value) ** 3


def out_quint(value: float) -> float:
    value = clamp01(value)
    return 1.0 - (1.0 - value) ** 5


def out_back(value: float, overshoot: float = 1.9) -> float:
    """Ease-out with a small overshoot, the snap used for popping text in."""
    value = clamp01(value) - 1.0
    return 1.0 + value * value * ((overshoot + 1.0) * value + overshoot)


def in_out(value: float) -> float:
    value = clamp01(value)
    return value * value * (3.0 - 2.0 * value)


def spring(value: float, *, damping: float = 6.0, frequency: float = 9.0) -> float:
    """Damped spring, the settle used for cards and panels.

    Overshoots once before resting, which reads as weight instead of a linear
    slide. Clamped at both ends so a scene never starts part-way in.
    """
    value = clamp01(value)
    if value <= 0.0:
        return 0.0
    if value >= 1.0:
        return 1.0
    return 1.0 - math.exp(-damping * value) * math.cos(frequency * value)


def stagger(t: float, index: int, count: int, spread: float = 0.4,
            length: float = 0.34) -> float:
    start = spread * index / max(1, count)
    return clamp01((t - start) / length)


def fade(layer: Image.Image, amount: float) -> Image.Image:
    if amount >= 0.999:
        return layer
    amount = clamp01(amount)
    out = layer.copy()
    out.putalpha(layer.getchannel("A").point(lambda v: int(v * amount)))
    return out


def pop_text(target: Image.Image, xy: tuple[float, float], value: str, font: ImageFont.FreeTypeFont,
             color: str, appear: float, *, scale_from: float = 0.88, rise: float = 20.0,
             alpha_scale: float = 1.0, overshoot: float = 1.9, rotation: float = 0.0,
             trail: float = 0.0) -> float:
    """Composite one word with a spring pop. Returns the drawn width."""
    if appear <= 0 or not value.strip():
        return font.getlength(value)
    ease = out_back(appear, overshoot)
    scale = scale_from + (1.0 - scale_from) * ease
    alpha = int(255 * clamp01(appear * 1.9) * alpha_scale)
    left, top, right, bottom = font.getbbox(value)
    pad = 6
    width = max(1, right - left + pad * 2)
    height = max(1, bottom - top + pad * 2)
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((pad - left, pad - top), value, font=font, fill=rgba(color, alpha))
    if abs(scale - 1.0) > 0.002:
        layer = layer.resize(
            (max(1, int(width * scale)), max(1, int(height * scale))), Image.BICUBIC
        )
    if abs(rotation) > 0.01:
        layer = layer.rotate(rotation * (1.0 - out_cubic(appear)), resample=Image.BICUBIC, expand=True)
    dy = int((1.0 - out_cubic(appear)) * rise)
    pos = (int(xy[0] - pad * scale), int(xy[1] - pad * scale + dy))
    if trail > 0 and appear < 0.85:
        ghost = layer.copy()
        ghost.putalpha(ghost.getchannel("A").point(lambda v: int(v * 0.22 * (1 - appear))))
        for step, weight in ((0.6, 0.5), (1.2, 0.25)):
            target.alpha_composite(ghost, (pos[0] + int(dy * step), pos[1] + int(rise * trail * step * weight)))
    target.alpha_composite(layer, pos)
    return font.getlength(value)


def pop_line(target: Image.Image, xy: tuple[float, float], line: str, font: ImageFont.FreeTypeFont,
             color: str, t: float, first: int, count: int, *, spread: float = 0.42,
             rise: float = 18.0) -> None:
    """Word-by-word reveal of a single line, staggered across the whole block."""
    x = float(xy[0])
    words = line.split(" ")
    for offset, word in enumerate(words):
        piece = word if offset == len(words) - 1 else word + " "
        appear = stagger(t, first + offset, count, spread=spread, length=0.3)
        x += pop_text(target, (x, xy[1]), piece, font, color, appear, rise=rise)
        if appear <= 0:
            x += font.getlength(piece)


_ACCENT_CHARS = set("0123456789")


def _emphasised(word: str) -> bool:
    """Numbers and acronyms carry the meaning in a technical line."""
    bare = word.strip(".,:;!?()[]\"'")
    if not bare:
        return False
    if any(char in _ACCENT_CHARS for char in bare):
        return True
    return len(bare) > 1 and bare.isupper() and bare.isalpha()


def kinetic_line(target: Image.Image, xy: tuple[float, float], line: str,
                 font: ImageFont.FreeTypeFont, color: str, t: float, first: int, count: int,
                 *, spread: float = 0.42, rise: float = 20.0, overshoot: float = 1.9,
                 accent: str | None = None, rotate: float = 0.0, trail: float = 0.0,
                 emphasise: bool = True) -> float:
    """Word-by-word spring reveal with emphasis and an optional motion trail."""
    x = float(xy[0])
    words = line.split(" ")
    for offset, word in enumerate(words):
        piece = word if offset == len(words) - 1 else word + " "
        appear = stagger(t, first + offset, count, spread=spread, length=0.3)
        tint = accent if accent and emphasise and _emphasised(word) else color
        sway = rotate * (1 if offset % 2 == 0 else -1)
        x += pop_text(target, (x, xy[1]), piece, font, tint, appear, rise=rise,
                      overshoot=overshoot, rotation=sway, trail=trail)
        if appear <= 0:
            x += font.getlength(piece)
    return x - float(xy[0])


def reveal(target: Image.Image, layer: Image.Image, pos: tuple[int, int], progress: float,
           *, axis: str = "x") -> None:
    """Wipe a layer in with a hard mask edge, the way a clip reveal animates."""
    progress = clamp01(progress)
    if progress <= 0.0:
        return
    width, height = layer.size
    if progress >= 0.999:
        target.alpha_composite(layer, pos)
        return
    if axis == "y":
        keep = max(1, int(height * progress))
        target.alpha_composite(layer.crop((0, 0, width, keep)), pos)
    else:
        keep = max(1, int(width * progress))
        target.alpha_composite(layer.crop((0, 0, keep, height)), pos)


def shine(target: Image.Image, box: tuple[int, int, int, int], progress: float,
          color: str = "#FFFFFF", *, width: float = 0.28, alpha: int = 42) -> None:
    """A soft light band sweeping across a panel, the classic card highlight."""
    progress = clamp01(progress)
    if progress <= 0.0 or progress >= 1.0:
        return
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w <= 0 or h <= 0:
        return
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    band = max(2, int(w * width))
    centre = int(-band + (w + band * 2) * progress)
    slant = int(h * 0.55)
    draw.polygon(
        [(centre, 0), (centre + band, 0), (centre + band + slant, h), (centre + slant, h)],
        fill=rgba(color, alpha),
    )
    layer = layer.filter(ImageFilter.GaussianBlur(max(2, int(w * 0.02))))
    target.alpha_composite(layer, (x0, y0))


def pulse_ring(draw: ImageDraw.ImageDraw, centre: tuple[float, float], radius: float,
               progress: float, color: str, *, width: float = 2.0) -> None:
    """Expanding ring, used when a node or badge lands."""
    progress = clamp01(progress)
    if progress <= 0.0 or progress >= 1.0:
        return
    r = radius * (0.6 + 1.5 * out_quint(progress))
    draw.ellipse(
        [centre[0] - r, centre[1] - r, centre[0] + r, centre[1] + r],
        outline=rgba(color, int(150 * (1.0 - progress))),
        width=max(1, int(width)),
    )


def dashed(draw: ImageDraw.ImageDraw, start: tuple[float, float], end: tuple[float, float],
           progress: float, color: str, *, width: float = 2.0, dash: float = 10.0,
           gap: float = 8.0) -> None:
    """Draw part of a dashed line, so edges and arrows can grow in."""
    progress = clamp01(progress)
    if progress <= 0.0:
        return
    dx, dy = end[0] - start[0], end[1] - start[1]
    length = math.hypot(dx, dy)
    if length <= 0.01:
        return
    ux, uy = dx / length, dy / length
    step = dash + gap
    travelled = 0.0
    limit = length * progress
    while travelled < limit:
        seg_end = min(travelled + dash, limit)
        draw.line(
            [(start[0] + ux * travelled, start[1] + uy * travelled),
             (start[0] + ux * seg_end, start[1] + uy * seg_end)],
            fill=color, width=max(1, int(width)),
        )
        travelled += step


def travel(start: tuple[float, float], end: tuple[float, float], progress: float) -> tuple[float, float]:
    progress = clamp01(progress)
    return (start[0] + (end[0] - start[0]) * progress,
            start[1] + (end[1] - start[1]) * progress)


_SPARKS: dict[tuple[int, int], list[tuple[float, float, float, float]]] = {}


def _spark_table(width: int, height: int) -> list[tuple[float, float, float, float]]:
    key = (width, height)
    if key not in _SPARKS:
        rng = random.Random(7)
        _SPARKS[key] = [
            (rng.random(), rng.random(), rng.uniform(0.35, 1.0), rng.uniform(0.4, 1.0))
            for _ in range(18)
        ]
    return _SPARKS[key]


def sparks(draw: ImageDraw.ImageDraw, size: tuple[int, int], t: float, seed: int,
           color: str = "#7DE9F7") -> None:
    """Slowly drifting motes: a cheap parallax layer that keeps the frame alive."""
    width, height = size
    for index, (fx, fy, speed, scale) in enumerate(_spark_table(width, height)):
        phase = (fy - t * 0.06 * speed) % 1.0
        y = phase * height
        x = fx * width + math.sin(seed + t * 2.4 + index) * width * 0.012
        radius = max(1.0, 1.6 * scale)
        alpha = int(38 + 26 * math.sin(seed * 2 + t * 3.1 + index))
        draw.ellipse([x - radius, y - radius, x + radius, y + radius],
                     fill=rgba(color, max(12, alpha)))


def camera(image: Image.Image, t: float, seed: int, zoom: float = 0.055) -> Image.Image:
    """Slow push-in with a slight pan, applied to the background plate."""
    if t <= 0.0:
        return image
    width, height = image.size
    zoom = 1.0 + zoom * (1.0 if seed % 2 == 0 else 1.15) * in_out(t)
    crop_w = max(2, int(width / zoom))
    crop_h = max(2, int(height / zoom))
    span_x = width - crop_w
    span_y = height - crop_h
    left = span_x * (0.5 + 0.10 * math.sin(seed * 1.3 + t * 1.7))
    top = span_y * (0.5 + 0.08 * math.cos(seed * 2.1 + t * 1.3))
    box = (int(left), int(top), int(left) + crop_w, int(top) + crop_h)
    return image.resize((width, height), Image.BILINEAR, box=box)
