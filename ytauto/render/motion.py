"""Easing curves, character/word reveals and slow camera drift.

Every scene animates through these helpers so entrances share one rhythm:
fast, slightly overshooting pops for text, softer slides for panels, and a
perpetual background push-in so nothing sits perfectly still.
"""

from __future__ import annotations

import math
import random

from PIL import Image, ImageDraw, ImageFont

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
             alpha_scale: float = 1.0) -> float:
    """Composite one word with overshoot pop. Returns the drawn width."""
    if appear <= 0 or not value.strip():
        return font.getlength(value)
    ease = out_back(appear)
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
    dy = int((1.0 - out_cubic(appear)) * rise)
    target.alpha_composite(layer, (int(xy[0] - pad * scale), int(xy[1] - pad * scale + dy)))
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


def camera(image: Image.Image, t: float, seed: int) -> Image.Image:
    """Slow push-in with a slight pan, applied to the background plate."""
    if t <= 0.0:
        return image
    width, height = image.size
    zoom = 1.0 + (0.05 if seed % 2 == 0 else 0.062) * in_out(t)
    crop_w = max(2, int(width / zoom))
    crop_h = max(2, int(height / zoom))
    span_x = width - crop_w
    span_y = height - crop_h
    left = span_x * (0.5 + 0.10 * math.sin(seed * 1.3 + t * 1.7))
    top = span_y * (0.5 + 0.08 * math.cos(seed * 2.1 + t * 1.3))
    box = (int(left), int(top), int(left) + crop_w, int(top) + crop_h)
    return image.resize((width, height), Image.BILINEAR, box=box)
