"""Animated backdrop layers, one per visual style.

The plate behind every scene is a static gradient. These layers move on top of
it, cheaply: a few dozen primitives per frame, drawn from cached tables so the
frame time stays dominated by text.
"""

from __future__ import annotations

import math
import random

from PIL import Image, ImageDraw

from ..theme import Theme
from . import motion as mot
from .draw import rgba

_CACHE: dict[tuple, object] = {}


def draw(img: Image.Image, theme: Theme, t: float, clock: float, seed: int) -> None:
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    painter = _BACKDROPS.get(theme.style.backdrop, _grid)
    painter(layer, theme, t, clock, seed)
    img.alpha_composite(layer)


# --------------------------------------------------------------------- grid
def _grid(layer: Image.Image, theme: Theme, t: float, clock: float, seed: int) -> None:
    """Drifting motes plus a slow light sweep across the dot grid."""
    draw = ImageDraw.Draw(layer)
    w, h = layer.size
    mot.sparks(draw, (w, h), t, seed, theme.palette.accent)

    sweep = (clock * 0.11 + seed * 0.2) % 1.6 - 0.3
    x = int(w * sweep)
    band = int(w * 0.22)
    draw.polygon(
        [(x, 0), (x + band, 0), (x + band - int(h * 0.45), h), (x - int(h * 0.45), h)],
        fill=rgba(theme.palette.accent, 8),
    )


# ----------------------------------------------------------------- terminal
_GLYPHS = ("{", "}", "=>", "</>", "0x1f", "def", "import", "&&", "::", "[]", "fn", "SELECT")


def _glyph_columns(size: tuple[int, int], scale: float) -> list[list[str]]:
    key = ("glyphs", size, round(scale, 2))
    if key not in _CACHE:
        rng = random.Random(11)
        rows = max(8, int(size[1] / (46 * scale)))
        columns = max(4, int(size[0] / (150 * scale)))
        _CACHE[key] = [
            [rng.choice(_GLYPHS) for _ in range(rows)] for _ in range(columns)
        ]
    return _CACHE[key]  # type: ignore[return-value]


def _glyph_strip(theme: Theme, size: tuple[int, int], index: int,
                 glyphs: list[str]) -> Image.Image:
    """One column rendered once, then scrolled by pasting: cheap per frame."""
    font = theme.mono(15)
    line_h = int(46 * theme.scale)
    key = ("strip", size, round(theme.scale, 3), index, theme.palette.accent2)
    if key not in _CACHE:
        strip = Image.new("RGBA", (int(160 * theme.scale), len(glyphs) * line_h + line_h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(strip)
        alpha = 11 + (index % 3) * 4
        for row, glyph in enumerate(glyphs):
            draw.text((0, row * line_h), glyph, font=font,
                      fill=rgba(theme.palette.accent2, alpha))
        _CACHE[key] = strip
    return _CACHE[key]  # type: ignore[return-value]


def _terminal(layer: Image.Image, theme: Theme, t: float, clock: float, seed: int) -> None:
    """Faint columns of code glyphs scrolling at different speeds."""
    draw = ImageDraw.Draw(layer)
    w, h = layer.size
    columns = _glyph_columns((w, h), theme.scale)
    step_x = w / len(columns)
    line_h = int(46 * theme.scale)
    for index, glyphs in enumerate(columns):
        strip = _glyph_strip(theme, (w, h), index, glyphs)
        drift = int((clock * (12.0 + (index % 4) * 7.0) + index * 37) % line_h)
        layer.alpha_composite(strip, (int(index * step_x + theme.px(10)), -drift))
    # A caret that keeps time, so the texture reads as a live terminal.
    if (clock % 1.2) < 0.7:
        draw.rectangle(
            [w - theme.px(46), h - theme.px(64), w - theme.px(32), h - theme.px(40)],
            fill=rgba(theme.palette.accent, 40),
        )


# -------------------------------------------------------------------- meter
def _meter(layer: Image.Image, theme: Theme, t: float, clock: float, seed: int) -> None:
    """Instrument ticks and a sweeping needle, no numbers or series."""
    draw = ImageDraw.Draw(layer)
    w, h = layer.size
    base_y = int(h * 0.82)
    draw.line([(0, base_y), (w, base_y)], fill=rgba(theme.palette.edge, 90), width=1)
    tick = int(theme.px(10))
    for index in range(0, w, max(24, int(56 * theme.scale))):
        height = tick if (index // 56) % 5 else tick * 2
        draw.line([(index, base_y), (index, base_y - height)],
                  fill=rgba(theme.palette.muted, 30), width=1)
    sweep = (math.sin(clock * 0.9) * 0.5 + 0.5)
    x = int(w * (0.08 + 0.84 * sweep))
    draw.line([(x, int(h * 0.2)), (x, base_y)], fill=rgba(theme.palette.accent, 26), width=max(1, theme.px(2)))
    for offset, alpha in ((0, 60), (18, 30), (36, 14)):
        draw.line([(x - offset, int(h * 0.2)), (x - offset, base_y)],
                  fill=rgba(theme.palette.accent, alpha // 3), width=1)


# -------------------------------------------------------------------- split
def _split(layer: Image.Image, theme: Theme, t: float, clock: float, seed: int) -> None:
    """Two wedges that breathe apart, the comparison frame."""
    draw = ImageDraw.Draw(layer)
    w, h = layer.size
    push = math.sin(clock * 0.7) * 0.012 + 0.012
    left = int(w * (0.34 + push))
    right = int(w * (0.66 + push))
    draw.polygon([(0, 0), (left, 0), (left - int(h * 0.18), h), (0, h)],
                 fill=rgba(theme.palette.accent, 12))
    draw.polygon([(w, 0), (right, 0), (right + int(h * 0.18), h), (w, h)],
                 fill=rgba(theme.palette.accent2, 10))
    draw.line([(left, 0), (left - int(h * 0.18), h)], fill=rgba(theme.palette.accent, 60), width=1)
    draw.line([(right, 0), (right + int(h * 0.18), h)], fill=rgba(theme.palette.accent2, 50), width=1)


# ------------------------------------------------------------------- ticker
_TICKER_WORDS = ("TECHNOLOGY", "RELEASES", "TOOLING", "SOFTWARE", "PLATFORMS", "DEVELOPERS")


def _ticker(layer: Image.Image, theme: Theme, t: float, clock: float, seed: int) -> None:
    """A scrolling wire band near the floor, like a news lower third."""
    draw = ImageDraw.Draw(layer)
    w, h = layer.size
    font = theme.mono(15)
    y = h - int(theme.px(46))
    draw.line([(0, y - theme.px(10)), (w, y - theme.px(10))],
              fill=rgba(theme.palette.accent, 40), width=1)
    text = "   •   ".join(_TICKER_WORDS) + "   •   "
    advance = draw.textlength(text, font=font)
    shift = (clock * 46) % advance
    x = -shift
    while x < w:
        draw.text((x, y), text, font=font, fill=rgba(theme.palette.accent, 34))
        x += advance


# ------------------------------------------------------------------- aurora
def _aurora(layer: Image.Image, theme: Theme, t: float, clock: float, seed: int) -> None:
    """Slow colour blooms, the documentary look."""
    draw = ImageDraw.Draw(layer)
    w, h = layer.size
    blobs = (
        (0.25, 0.22, theme.palette.accent, 0.9),
        (0.78, 0.38, theme.palette.accent2, 0.7),
        (0.45, 0.85, theme.style.glow, 0.6),
    )
    for index, (fx, fy, color, speed) in enumerate(blobs):
        cx = w * (fx + 0.05 * math.sin(clock * 0.22 * speed + index))
        cy = h * (fy + 0.04 * math.cos(clock * 0.18 * speed + index * 2))
        radius = min(w, h) * (0.42 + 0.05 * math.sin(clock * 0.3 + index))
        for ring in range(7, 0, -1):
            r = radius * ring / 7
            draw.ellipse([cx - r, cy - r * 0.75, cx + r, cy + r * 0.75],
                         fill=rgba(color, 5 if ring > 4 else 7))


# ---------------------------------------------------------------- blueprint
def _blueprint(layer: Image.Image, theme: Theme, t: float, clock: float, seed: int) -> None:
    """Drafting paper: fine grid, crosshairs and slow construction circles."""
    draw = ImageDraw.Draw(layer)
    w, h = layer.size
    step = max(18, int(38 * theme.scale))
    for x in range(0, w, step):
        draw.line([(x, 0), (x, h)], fill=rgba(theme.palette.edge, 26), width=1)
    for y in range(0, h, step):
        draw.line([(0, y), (w, y)], fill=rgba(theme.palette.edge, 26), width=1)
    cx, cy = w * 0.72, h * 0.28
    draw.line([(cx - theme.px(26), cy), (cx + theme.px(26), cy)], fill=rgba(theme.palette.accent, 34), width=1)
    draw.line([(cx, cy - theme.px(26)), (cx, cy + theme.px(26))], fill=rgba(theme.palette.accent, 34), width=1)
    for index in range(3):
        radius = theme.px(60 + index * 46) * (0.9 + 0.1 * math.sin(clock * 0.5 + index))
        draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                     outline=rgba(theme.palette.accent, 18), width=1)


# --------------------------------------------------------------------- scan
def _rain_tile(theme: Theme, size: tuple[int, int]) -> Image.Image:
    key = ("rain", size, round(theme.scale, 3), theme.palette.accent2)
    if key not in _CACHE:
        w, h = size
        tile = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(tile)
        font = theme.mono(14)
        rng = random.Random(3)
        for column in range(0, w, max(30, int(64 * theme.scale))):
            for row in range(6):
                if rng.random() > 0.55:
                    continue
                draw.text((column, row * int(theme.px(84))), "1" if rng.random() > 0.5 else "0",
                          font=font, fill=rgba(theme.palette.accent2, 14))
        _CACHE[key] = tile
    return _CACHE[key]  # type: ignore[return-value]


def _scan(layer: Image.Image, theme: Theme, t: float, clock: float, seed: int) -> None:
    """A slow scan bar and binary rain: the security frame."""
    draw = ImageDraw.Draw(layer)
    w, h = layer.size
    tile = _rain_tile(theme, (w, h))
    shift = int((clock * 22) % h)
    layer.alpha_composite(tile, (0, shift - h))
    layer.alpha_composite(tile, (0, shift))
    y = int((clock * 90) % (h + 160)) - 80
    for offset, alpha in ((0, 26), (-14, 12), (-30, 6)):
        draw.rectangle([0, y + offset, w, y + offset + int(theme.px(2))],
                       fill=rgba(theme.palette.accent, alpha))


# --------------------------------------------------------------------- mesh
def _mesh(layer: Image.Image, theme: Theme, t: float, clock: float, seed: int) -> None:
    """Soft floating cards drifting behind the advice."""
    draw = ImageDraw.Draw(layer)
    w, h = layer.size
    for index in range(5):
        phase = clock * 0.12 + index * 1.7
        cw = int(theme.px(190 + index * 26))
        ch = int(theme.px(120 + index * 14))
        cx = int(w * (0.15 + 0.18 * index) + math.sin(phase) * theme.px(16))
        cy = int(h * (0.3 + 0.12 * (index % 3)) + math.cos(phase * 1.3) * theme.px(20))
        color = theme.palette.accent if index % 2 == 0 else theme.palette.accent2
        draw.rounded_rectangle([cx, cy, cx + cw, cy + ch], radius=int(theme.px(16)),
                               outline=rgba(color, 20), width=1)


_BACKDROPS = {
    "grid": _grid,
    "terminal": _terminal,
    "meter": _meter,
    "split": _split,
    "ticker": _ticker,
    "aurora": _aurora,
    "blueprint": _blueprint,
    "scan": _scan,
    "mesh": _mesh,
}
