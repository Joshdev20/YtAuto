"""Common frame composition: header, progress bar, lower third, safe areas."""

from __future__ import annotations

from dataclasses import dataclass

from PIL import Image, ImageDraw

from ..config import VideoSpec
from ..scene import Scene
from ..theme import Theme, clamp01
from . import backdrops, motion


@dataclass
class Frame:
    theme: Theme
    spec: VideoSpec
    scene: Scene
    index: int
    total: int
    plan_title: str

    def __post_init__(self) -> None:
        t = self.theme
        self.w, self.h = t.width, t.height
        self.margin = t.margin
        self.header_h = int(52 * t.scale)
        self.footer_h = int(30 * t.scale)
        caption_h = int(74 * t.scale) if self.scene.caption else 0
        top = self.margin + (self.header_h if self.scene.kind not in ("title", "outro") else 0)
        self.content = (
            self.margin,
            top + int(18 * t.scale),
            self.w - self.margin,
            self.h - self.margin - self.footer_h - caption_h,
        )

    def window_box(self, needed_h: int, min_ratio: float = 0.45,
                   top_offset: int = 0) -> tuple[int, int, int, int]:
        """A vertically centred content box sized to the content, capped to safe area."""
        x0, y0, x1, y1 = self.content
        y0 += top_offset
        available = y1 - y0
        height = max(int(available * min_ratio), min(available, int(needed_h)))
        top = y0 + (available - height) // 2
        return x0, top, x1, top + height

    @property
    def content_size(self) -> tuple[int, int]:
        x0, y0, x1, y1 = self.content
        return max(1, x1 - x0), max(1, y1 - y0)

    def canvas(self, progress: float, t: float = 0.0, transparent: bool = False,
               clock: float | None = None) -> Image.Image:
        theme = self.theme
        clock = t * (self.scene.duration or 1.0) if clock is None else clock
        if transparent:
            img = Image.new("RGBA", (self.w, self.h), (0, 0, 0, 0))
        else:
            plate = motion.camera(theme.background(self.index % 2), t, self.index,
                                  zoom=theme.style.camera_zoom)
            img = plate.convert("RGBA")
            backdrops.draw(img, theme, t, clock, self.index)
        draw = ImageDraw.Draw(img)
        if self.scene.kind not in ("title", "outro"):
            kicker_font = theme.mono(16 if not theme.vertical else 14)
            y = self.margin
            draw.ellipse(
                [
                    self.margin,
                    y + theme.px(4),
                    self.margin + theme.px(7),
                    y + theme.px(11),
                ],
                fill=theme.palette.accent,
            )
            label = (self.plan_title or "technical explainer").upper()[:54]
            theme.tracked(
                draw,
                (self.margin + theme.px(16), y),
                label,
                kicker_font,
                theme.palette.muted,
                tracking=0.14,
            )
            if theme.style.chrome != "quiet":
                counter = f"{self.index + 1:02d} / {self.total:02d}"
                cw = draw.textlength(counter, font=kicker_font)
                draw.text(
                    (self.w - self.margin - cw, y),
                    counter,
                    font=kicker_font,
                    fill=theme.palette.dim,
                )
            if theme.style.chrome == "ticks":
                self._corner_ticks(draw)

        self._progress_rail(draw, progress)
        return img

    def _corner_ticks(self, draw: ImageDraw.ImageDraw) -> None:
        """Four corner brackets: the broadcast/technical frame."""
        theme = self.theme
        size = theme.px(18)
        inset = theme.px(26)
        color = theme.palette.accent
        for x, y, dx, dy in (
            (inset, inset, 1, 1),
            (self.w - inset, inset, -1, 1),
            (inset, self.h - inset, 1, -1),
            (self.w - inset, self.h - inset, -1, -1),
        ):
            draw.line([(x, y), (x + size * dx, y)], fill=rgba_hex(color, 90), width=1)
            draw.line([(x, y), (x, y + size * dy)], fill=rgba_hex(color, 90), width=1)

    def _progress_rail(self, draw: ImageDraw.ImageDraw, progress: float) -> None:
        theme = self.theme
        chrome = theme.style.chrome
        rail_y = self.h - int(5 * theme.scale)
        draw.rectangle([0, rail_y, self.w, self.h], fill="#0A1018")
        filled = int(self.w * clamp01(progress))
        if filled <= 0:
            return
        accent = theme.palette.accent
        draw.rectangle([0, rail_y, filled, self.h], fill=accent)
        draw.rectangle(
            [max(0, filled - int(60 * theme.scale)), rail_y, filled, self.h],
            fill=rgba_hex("#FFFFFF", 180),
        )
        if chrome == "ticks":
            step = max(12, int(38 * theme.scale))
            for x in range(0, self.w, step):
                draw.line([(x, rail_y), (x, rail_y + int(3 * theme.scale))],
                          fill=rgba_hex("#05080C", 120), width=1)

    def finish(self, img: Image.Image, progress: float) -> Image.Image:
        theme = self.theme
        if self.scene.caption and self.scene.kind not in ("code", "title", "section"):
            self._draw_caption(img)
        if self.scene.kind in ("title", "outro"):
            # Re-draw progress rail on top of the caption area.
            self._progress_rail(ImageDraw.Draw(img), progress)
        return img

    def _draw_caption(self, img: Image.Image) -> None:
        theme = self.theme
        text = self.scene.caption or ""
        font = theme.semibold(27 if not theme.vertical else 24)
        max_width = self.w - 2 * self.margin - theme.px(40)
        lines = theme.wrap(text, font, max_width)[:2]
        if not lines:
            return
        line_h = theme.px(35 if not theme.vertical else 32)
        box_h = line_h * len(lines) + theme.px(22)
        x0 = self.margin
        y1 = self.h - theme.px(28)
        y0 = y1 - box_h
        layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        draw.rounded_rectangle(
            [x0, y0, self.w - self.margin, y1],
            radius=theme.px(10),
            fill=(8, 13, 19, 205),
            outline=(30, 44, 59, 255),
            width=1,
        )
        draw.rounded_rectangle(
            [x0, y0 + theme.px(8), x0 + theme.px(3), y1 - theme.px(8)],
            radius=2,
            fill=theme.palette.accent,
        )
        for i, line in enumerate(lines):
            draw.text(
                (x0 + theme.px(20), y0 + theme.px(11) + i * line_h),
                line,
                font=font,
                fill=theme.palette.text,
            )
        img.alpha_composite(layer)


def rgba_hex(color: str, alpha: int) -> tuple[int, int, int, int]:
    return _rgba(color, alpha)


def _rgba(color: str, alpha: int) -> tuple[int, int, int, int]:
    color = color.lstrip("#")
    return (int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16), alpha)
