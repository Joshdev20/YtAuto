"""Visual identity: dark developer theme, fonts and reusable drawing helpers."""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .logging_utils import get_logger
from .render.style import DEFAULT_STYLE, VisualStyle

log = get_logger("ytauto.theme")

FONT_SOURCES = {
    "mono": [
        "https://github.com/JetBrains/JetBrainsMono/raw/master/fonts/ttf/JetBrainsMono-Regular.ttf",
        "https://raw.githubusercontent.com/google/fonts/main/ofl/jetbrainsmono/JetBrainsMono%5Bwght%5D.ttf",
    ],
    "mono-medium": [
        "https://github.com/JetBrains/JetBrainsMono/raw/master/fonts/ttf/JetBrainsMono-Medium.ttf",
        "https://github.com/JetBrains/JetBrainsMono/raw/master/fonts/ttf/JetBrainsMono-Regular.ttf",
    ],
    "mono-bold": [
        "https://github.com/JetBrains/JetBrainsMono/raw/master/fonts/ttf/JetBrainsMono-Bold.ttf",
        "https://github.com/JetBrains/JetBrainsMono/raw/master/fonts/ttf/JetBrainsMono-Regular.ttf",
    ],
    "sans": [
        "https://raw.githubusercontent.com/google/fonts/main/ofl/inter/Inter%5Bopsz,wght%5D.ttf",
    ],
    "sans-semibold": [
        "https://raw.githubusercontent.com/google/fonts/main/ofl/inter/Inter%5Bopsz,wght%5D.ttf",
    ],
    "sans-bold": [
        "https://raw.githubusercontent.com/google/fonts/main/ofl/inter/Inter%5Bopsz,wght%5D.ttf",
    ],
}

FALLBACK_FONTS = {
    "mono": ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"],
    "mono-medium": ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"],
    "mono-bold": ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"],
    "sans": ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
    "sans-semibold": ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    "sans-bold": ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
}

VARIATIONS = {
    "sans": "Regular",
    "sans-semibold": "SemiBold",
    "sans-bold": "Bold",
}


@dataclass(frozen=True)
class Palette:
    bg0: str = "#05080C"
    bg1: str = "#0B1119"
    bg2: str = "#111A25"
    panel: str = "#0C131C"
    panel_alt: str = "#101A25"
    edge: str = "#1E2C3B"
    edge_soft: str = "#16212D"
    text: str = "#E8EFF6"
    text_soft: str = "#C3CFDC"
    muted: str = "#8A9AAC"
    dim: str = "#5B6B7D"
    accent: str = "#22D3EE"
    accent_dim: str = "#0E7490"
    accent2: str = "#A78BFA"
    accent3: str = "#34D399"
    warn: str = "#FBBF24"
    error: str = "#F87171"
    # syntax
    kw: str = "#C678DD"
    str_: str = "#98C379"
    num: str = "#D19A66"
    com: str = "#5F6B7A"
    fn: str = "#61AFEF"
    cls: str = "#E5C07B"
    op: str = "#56B6C2"
    punc: str = "#A6B3C2"


PALETTE = Palette()


def _style_palette(style: VisualStyle) -> Palette:
    """Base palette with the category's accents swapped in."""
    return replace(
        PALETTE,
        accent=style.accent,
        accent2=style.accent2,
        accent_dim=style.glow,
        accent3=style.accent2,
    )


def _download(urls: list[str], dest: Path) -> bool:
    import requests

    for url in urls:
        try:
            response = requests.get(url, timeout=60, allow_redirects=True)
            if response.status_code == 200 and len(response.content) > 20_000:
                dest.write_bytes(response.content)
                log.info("font downloaded: %s", dest.name)
                return True
        except Exception as exc:  # pragma: no cover - network dependent
            log.warning("font download failed (%s): %s", url, exc)
    return False


def ensure_fonts(font_dir: Path) -> dict[str, Path]:
    """Return a mapping role -> font file, downloading or falling back as needed."""
    font_dir.mkdir(parents=True, exist_ok=True)
    resolved: dict[str, Path] = {}
    for role, urls in FONT_SOURCES.items():
        suffix = ".ttf"
        dest = font_dir / f"{role}{suffix}"
        if not dest.exists() or dest.stat().st_size < 20_000:
            if not _download(urls, dest):
                for fallback in FALLBACK_FONTS[role]:
                    if Path(fallback).exists():
                        dest = Path(fallback)
                        break
        if dest.exists():
            resolved[role] = dest
    return resolved


def track_gap(font: ImageFont.FreeTypeFont, tracking: float) -> float:
    """Extra pixels between tracked glyphs, relative to the font size.

    ``px(1)`` is clamped to a 10px floor, so it cannot be used as a spacing unit.
    """
    return max(0.0, font.size * tracking)


class Theme:
    """Font cache and canvas helpers for one output resolution."""

    def __init__(self, width: int, height: int, font_dir: Path,
                 style: VisualStyle | None = None):
        self.width = width
        self.height = height
        self.style = style or DEFAULT_STYLE
        self.palette = _style_palette(self.style)
        self.vertical = height > width
        base = min(width, height) / 1080.0
        self.scale = base * (1.12 if self.vertical else 1.0)
        self.font_files = ensure_fonts(font_dir)
        self.margin = int((64 if self.vertical else 92) * base)
        self._bg_cache: dict[tuple[int, int], Image.Image] = {}

    # ---------------------------------------------------------------- fonts
    def px(self, size: float) -> int:
        """Scale a design pixel value, keeping hairlines visible but proportional."""
        return max(max(1, int(round(10 * self.scale))), int(round(size * self.scale)))

    @lru_cache(maxsize=64)
    def font(self, role: str, size: float) -> ImageFont.FreeTypeFont:
        path = self.font_files.get(role) or self.font_files.get("sans")
        if path is None:
            return ImageFont.load_default()
        px = self.px(size)
        try:
            font = ImageFont.truetype(str(path), px)
        except Exception:
            return ImageFont.load_default()
        variation = VARIATIONS.get(role)
        if variation:
            try:
                names = {name.decode() if isinstance(name, bytes) else name for name in font.get_variation_names()}
                if variation in names:
                    font.set_variation_by_name(variation)
            except Exception:
                pass
        return font

    def mono(self, size: float) -> ImageFont.FreeTypeFont:
        return self.font("mono", size)

    def mono_bold(self, size: float) -> ImageFont.FreeTypeFont:
        return self.font("mono-bold", size)

    def sans(self, size: float) -> ImageFont.FreeTypeFont:
        return self.font("sans", size)

    def semibold(self, size: float) -> ImageFont.FreeTypeFont:
        return self.font("sans-semibold", size)

    def bold(self, size: float) -> ImageFont.FreeTypeFont:
        return self.font("sans-bold", size)

    # ----------------------------------------------------------- background
    def background(self, variant: int = 0) -> Image.Image:
        key = (self.width, self.height, variant)
        if key in self._bg_cache:
            return self._bg_cache[key].copy()

        w, h = self.width, self.height
        img = Image.new("RGB", (w, h), self.palette.bg0)
        draw = ImageDraw.Draw(img)
        for y in range(h):
            t = y / max(1, h - 1)
            color = _lerp_color(self.palette.bg0, self.palette.bg2 if variant % 2 == 0 else self.palette.bg1, t * 0.9)
            draw.line([(0, y), (w, y)], fill=color)

        # Soft accent glow, position varies per variant so scenes differ subtly.
        glow = Image.new("RGB", (w, h), "#000000")
        gdraw = ImageDraw.Draw(glow)
        spots = [
            (int(w * (0.78 if variant % 2 == 0 else 0.2)), int(h * 0.12), self.style.glow),
            (int(w * (0.15 if variant % 2 == 0 else 0.85)), int(h * 0.9), "#1E1B4B"),
        ]
        for cx, cy, color in spots:
            radius = int(min(w, h) * 0.5)
            for i in range(6, 0, -1):
                r = int(radius * i / 6)
                alpha = 7 if i == 6 else 2
                gdraw.ellipse(
                    [cx - r, cy - r * 0.7, cx + r, cy + r * 0.7],
                    fill=_scale_color(color, alpha / 100),
                )
        glow = glow.filter(ImageFilter.GaussianBlur(radius=int(min(w, h) * 0.06)))
        img = _screen(img, glow)

        # Dot grid.
        grid = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(grid)
        step = int(44 * self.scale)
        dot = max(1, int(1.4 * self.scale))
        for x in range(step, w, step):
            for y in range(step, h, step):
                gd.ellipse([x - dot, y - dot, x + dot, y + dot], fill=(255, 255, 255, 12))
        img = Image.alpha_composite(img.convert("RGBA"), grid).convert("RGB")

        # Edge shade. A rounded-rectangle falloff keeps the corners calm without
        # drawing an ellipse over the frame, which reads as a spotlight on a phone.
        shade = _edge_shade(w, h)
        img = Image.composite(Image.eval(img, lambda value: int(value * 0.80)), img, shade)
        self._bg_cache[key] = img
        return img.copy()

    # -------------------------------------------------------------- chrome
    def panel(self, size: tuple[int, int], *, radius: float = 18, fill: str | None = None,
              edge: str | None = None, shadow: bool = True) -> Image.Image:
        w, h = size
        radius_px = int(radius * self.scale)
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        draw.rounded_rectangle(
            [0, 0, w - 1, h - 1],
            radius=radius_px,
            fill=fill or self.palette.panel,
            outline=edge or self.palette.edge,
            width=max(1, int(1.2 * self.scale)),
        )
        if shadow:
            shadow_layer = Image.new("RGBA", (w + 80, h + 80), (0, 0, 0, 0))
            sd = ImageDraw.Draw(shadow_layer)
            sd.rounded_rectangle([40, 46, w + 39, h + 45], radius=radius_px, fill=(0, 0, 0, 140))
            shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(int(16 * self.scale)))
            shadow_layer.alpha_composite(layer, (40, 40))
            return shadow_layer
        return layer

    def window(self, size: tuple[int, int], title: str, *, accent: str | None = None,
               subtitle: str | None = None) -> Image.Image:
        """A terminal/editor style window with a title bar."""
        w, h = size
        bar_h = int(46 * self.scale)
        img = self.panel((w, h), radius=16, fill=self.palette.panel_alt)
        draw = ImageDraw.Draw(img)
        # Title bar
        draw.rounded_rectangle([0, 0, w - 1, bar_h + 16], radius=16, fill="#0A111A")
        draw.rectangle([0, bar_h, w - 1, bar_h + 16], fill="#0A111A")
        draw.line([(0, bar_h), (w, bar_h)], fill=self.palette.edge_soft, width=1)
        for i, color in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
            cx = int((26 + i * 22) * self.scale)
            r = int(6 * self.scale)
            draw.ellipse([cx - r, bar_h // 2 - r, cx + r, bar_h // 2 + r], fill=color)
        font = self.mono(15)
        label = title
        tw = draw.textlength(label, font=font)
        draw.text(((w - tw) / 2, bar_h / 2 - self.px(9)), label, font=font, fill=self.palette.muted)
        if accent:
            draw.rounded_rectangle(
                [int(14 * self.scale), bar_h - int(3 * self.scale), int(14 * self.scale) + int(60 * self.scale), bar_h],
                radius=2,
                fill=accent,
            )
        if subtitle:
            sub_font = self.mono(13)
            draw.text((int(14 * self.scale), bar_h + int(8 * self.scale)), subtitle, font=sub_font, fill=self.palette.dim)
        return img

    # ---------------------------------------------------------------- text
    def wrap(self, text: str, font: ImageFont.FreeTypeFont, max_width: float) -> list[str]:
        words = text.split()
        lines: list[str] = []
        current = ""
        for word in words:
            candidate = f"{current} {word}".strip()
            if _text_width(candidate, font) <= max_width or not current:
                current = candidate
            else:
                lines.append(current)
                current = word
        if current:
            lines.append(current)
        return lines

    def fit_heading(self, text: str, max_width: float, max_lines: int = 3,
                    start: float = 64, minimum: float = 30) -> tuple[ImageFont.FreeTypeFont, list[str]]:
        size = start
        while size > minimum:
            font = self.semibold(size)
            lines = self.wrap(text, font, max_width)
            if len(lines) <= max_lines:
                return font, lines
            size -= 2
        font = self.semibold(minimum)
        return font, self.wrap(text, font, max_width)[:max_lines]

    def tracked(self, draw: ImageDraw.ImageDraw, xy: tuple[float, float], text: str,
                font: ImageFont.FreeTypeFont, fill: str, tracking: float = 0.18) -> None:
        x, y = xy
        gap = track_gap(font, tracking)
        for char in text:
            draw.text((x, y), char, font=font, fill=fill)
            x += draw.textlength(char, font=font) + gap


def _text_width(text: str, font: ImageFont.FreeTypeFont) -> float:
    return font.getlength(text)


def _lerp_color(a: str, b: str, t: float) -> tuple[int, int, int]:
    ar, ag, ab = _hex(a)
    br, bg, bb = _hex(b)
    return (int(ar + (br - ar) * t), int(ag + (bg - ag) * t), int(ab + (bb - ab) * t))


def _hex(color: str) -> tuple[int, int, int]:
    color = color.lstrip("#")
    return tuple(int(color[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _scale_color(color: str, factor: float) -> tuple[int, int, int]:
    r, g, b = _hex(color)
    return (int(r * factor), int(g * factor), int(b * factor))


def _screen(base: Image.Image, glow: Image.Image) -> Image.Image:
    from PIL import ImageChops

    return ImageChops.add(base, glow, scale=1.0, offset=0)


def _edge_shade(w: int, h: int) -> Image.Image:
    """Mask that is black in the middle and white at the frame edge."""
    mask = Image.new("L", (w, h), 255)
    draw = ImageDraw.Draw(mask)
    inset = int(min(w, h) * 0.09)
    draw.rounded_rectangle(
        [inset, inset, w - inset, h - inset],
        radius=int(min(w, h) * 0.08),
        fill=0,
    )
    return mask.filter(ImageFilter.GaussianBlur(int(min(w, h) * 0.075)))


def add_grain(img: Image.Image, amount: float = 5.0, seed: int = 0) -> Image.Image:
    """Very light film grain so flat gradients do not band on video encodes."""
    rng = random.Random(seed)
    w, h = img.size
    small = Image.new("L", (w // 3, h // 3))
    small.putdata([128 + int(rng.gauss(0, amount)) for _ in range(small.width * small.height)])
    noise = small.resize((w, h), Image.BILINEAR).convert("RGB")
    return Image.blend(img.convert("RGB"), noise, 0.035)


def ease(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def clamp01(t: float) -> float:
    return max(0.0, min(1.0, t))


def pulse(t: float, period: float = 2.0) -> float:
    return 0.5 + 0.5 * math.sin(2 * math.pi * t / period)
