"""Scene dispatcher: turns a Scene into frames."""

from __future__ import annotations

from PIL import Image

from ..config import VideoSpec
from ..scene import Plan, Scene
from ..theme import Theme
from . import code as code_scenes
from . import visuals
from .frame import Frame

ANIMATED_KINDS = {
    "title", "section", "bullets", "stat", "code", "terminal", "diagram",
    "api", "browser", "outro",
}


class SceneRenderer:
    def __init__(self, theme: Theme, spec: VideoSpec, plan: Plan, scene: Scene,
                 index: int, total: int):
        self.theme = theme
        self.spec = spec
        self.plan = plan
        self.scene = scene
        self.index = index
        self.total = total
        self.frame = Frame(theme, spec, scene, index, total, plan.title)

    @property
    def animated(self) -> bool:
        return self.scene.kind in ANIMATED_KINDS

    def draw(self, t: float, clock: float | None = None) -> Image.Image:
        t = max(0.0, min(1.0, t))
        clock = clock if clock is not None else t * (self.scene.duration or 1.0)
        progress = (self.index + t) / max(1, self.total)
        canvas = self.frame.canvas(progress, t)
        kind = self.scene.kind
        if kind == "title":
            img = visuals.render_title(self.frame, t, clock, canvas)
        elif kind == "section":
            img = visuals.render_section(self.frame, t, clock, canvas)
        elif kind in ("bullets", "outro"):
            img = visuals.render_bullets(self.frame, t, clock, canvas)
        elif kind == "stat":
            img = visuals.render_stat(self.frame, t, clock, canvas)
        elif kind == "code":
            img = code_scenes.render_code(self.frame, t, clock, canvas)
        elif kind == "terminal":
            img = code_scenes.render_terminal(self.frame, t, clock, canvas)
        elif kind == "diagram":
            img = visuals.render_diagram(self.frame, t, clock, canvas)
        elif kind == "api":
            img = visuals.render_api(self.frame, t, clock, canvas)
        elif kind == "browser":
            img = visuals.render_browser(self.frame, t, clock, canvas)
        else:
            img = canvas
        return self.frame.finish(img, progress)

    def stock_overlay(self) -> Image.Image:
        canvas = self.frame.canvas((self.index + 1) / max(1, self.total), transparent=True)
        overlay = visuals.render_stock_overlay(self.frame, canvas)
        if self.scene.caption:
            self.frame._draw_caption(overlay)
        return overlay
