"""Small drawing primitives shared by the scene renderers."""

from __future__ import annotations

import json
import math
from typing import Any, Iterable, Sequence

from PIL import Image, ImageDraw, ImageFont


def rgb(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def rgba(color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    r, g, b = rgb(color)
    return r, g, b, max(0, min(255, int(alpha)))


def blend(a: str, b: str, t: float) -> str:
    ar, ag, ab = rgb(a)
    br, bg, bb = rgb(b)
    return "#%02X%02X%02X" % (
        int(ar + (br - ar) * t),
        int(ag + (bg - ag) * t),
        int(ab + (bb - ab) * t),
    )


def new_layer(size: tuple[int, int]) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    return img, ImageDraw.Draw(img)


def text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    value: str,
    font: ImageFont.FreeTypeFont,
    color: str,
    alpha: int = 255,
) -> None:
    draw.text(xy, value, font=font, fill=rgba(color, alpha))


def text_center(
    draw: ImageDraw.ImageDraw,
    center: tuple[float, float],
    value: str,
    font: ImageFont.FreeTypeFont,
    color: str,
    alpha: int = 255,
) -> None:
    width = draw.textlength(value, font=font)
    ascent, descent = font.getmetrics()
    draw.text(
        (center[0] - width / 2, center[1] - (ascent + descent) / 2),
        value,
        font=font,
        fill=rgba(color, alpha),
    )


def text_mid(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    value: str,
    font: ImageFont.FreeTypeFont,
    color: str | tuple[int, ...],
) -> None:
    """Draw left-aligned text vertically centred on ``xy[1]``."""
    ascent, descent = font.getmetrics()
    draw.text((xy[0], xy[1] - (ascent + descent) / 2), value, font=font, fill=color)


def rounded(
    draw: ImageDraw.ImageDraw,
    box: Sequence[float],
    radius: float,
    fill: str | None = None,
    outline: str | None = None,
    width: int = 1,
    alpha: int = 255,
    fill_alpha: int | None = None,
) -> None:
    draw.rounded_rectangle(
        list(box),
        radius=radius,
        fill=rgba(fill, fill_alpha if fill_alpha is not None else alpha) if fill else None,
        outline=rgba(outline, alpha) if outline else None,
        width=width,
    )


def pill(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    value: str,
    font: ImageFont.FreeTypeFont,
    fg: str,
    bg: str,
    pad_x: float = 12,
    pad_y: float = 6,
    alpha: int = 255,
    border: str | None = None,
) -> tuple[float, float]:
    x, y = xy
    ascent, descent = font.getmetrics()
    h = ascent + descent + pad_y * 2
    w = draw.textlength(value, font=font) + pad_x * 2
    draw.rounded_rectangle(
        [x, y, x + w, y + h],
        radius=h / 2,
        fill=rgba(bg, alpha),
        outline=rgba(border, alpha) if border else None,
        width=1,
    )
    draw.text((x + pad_x, y + pad_y), value, font=font, fill=rgba(fg, alpha))
    return w, h


def arrow_head(
    draw: ImageDraw.ImageDraw,
    tip: tuple[float, float],
    angle: float,
    size: float,
    color: str,
    alpha: int = 255,
) -> None:
    x, y = tip
    left = (x - size * math.cos(angle - 0.42), y - size * math.sin(angle - 0.42))
    right = (x - size * math.cos(angle + 0.42), y - size * math.sin(angle + 0.42))
    draw.polygon([tip, left, right], fill=rgba(color, alpha))


def bezier(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    t: float,
) -> tuple[float, float]:
    mt = 1 - t
    x = mt**3 * p0[0] + 3 * mt**2 * t * p1[0] + 3 * mt * t**2 * p2[0] + t**3 * p3[0]
    y = mt**3 * p0[1] + 3 * mt**2 * t * p1[1] + 3 * mt * t**2 * p2[1] + t**3 * p3[1]
    return x, y


def bezier_points(
    p0: tuple[float, float],
    p1: tuple[float, float],
    p2: tuple[float, float],
    p3: tuple[float, float],
    steps: int = 40,
    progress: float = 1.0,
) -> list[tuple[float, float]]:
    count = max(2, int(steps * max(0.02, progress)))
    return [bezier(p0, p1, p2, p3, i / (count - 1)) for i in range(count)]


def pretty_json(value: Any, max_lines: int = 14) -> list[str]:
    if isinstance(value, str):
        text = value
    else:
        try:
            text = json.dumps(value, indent=2, ensure_ascii=False)
        except (TypeError, ValueError):
            text = str(value)
    lines = text.split("\n")
    if len(lines) > max_lines:
        lines = lines[:max_lines] + ["…"]
    return lines


def shorten(value: str, limit: int, strip: bool = True) -> str:
    value = value.strip() if strip else value
    return value if len(value) <= limit else value[: limit - 1] + "…"


def fit_text(draw: ImageDraw.ImageDraw, value: str, font: ImageFont.FreeTypeFont,
             max_width: float) -> str:
    """Trim text with an ellipsis until it is narrower than ``max_width``."""
    if max_width <= 1 or draw.textlength(value, font=font) <= max_width:
        return value
    low, high = 0, len(value)
    while low < high:
        middle = (low + high + 1) // 2
        candidate = value[:middle].rstrip() + "…"
        if draw.textlength(candidate, font=font) <= max_width:
            low = middle
        else:
            high = middle - 1
    return value[:low].rstrip() + "…"


def iter_rows(items: Sequence[Any], per_row: int) -> Iterable[Sequence[Any]]:
    for i in range(0, len(items), per_row):
        yield items[i : i + per_row]


def drop_shadow(img: Image.Image, offset: tuple[int, int], blur: int, alpha: int = 110) -> Image.Image:
    from PIL import ImageFilter

    shadow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    shadow.putalpha(img.getchannel("A").point(lambda v: int(v * alpha / 255)))
    shadow = shadow.filter(ImageFilter.GaussianBlur(blur))
    out = Image.new("RGBA", img.size, (0, 0, 0, 0))
    out.alpha_composite(shadow, offset)
    out.alpha_composite(img)
    return out
