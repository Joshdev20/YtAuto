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

# Renderers animate entrances against a normalised ``t``. Mapping that value
# through wall-clock seconds keeps a three-second entrance at three seconds
# whether the scene runs for five seconds or twenty.
ENTRANCE_SECONDS = {
    "title": 1.1,
    "section": 0.8,
    "bullets": 1.0,
    "outro": 1.0,
    "stat": 1.0,
    "diagram": 1.1,
    "code": 3.0,
    "terminal": 2.2,
    "api": 3.0,
    "browser": 3.6,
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

    def entrance(self, t: float) -> float:
        """Map scene progress to entrance progress at a fixed wall-clock rate."""
        window = ENTRANCE_SECONDS.get(self.scene.kind)
        if window is None:
            return t
        duration = self.scene.duration or window
        return max(0.0, min(1.0, t * duration / window))

    def draw(self, t: float, clock: float | None = None) -> Image.Image:
        t = max(0.0, min(1.0, t))
        clock = clock if clock is not None else t * (self.scene.duration or 1.0)
        progress = (self.index + t) / max(1, self.total)
        canvas = self.frame.canvas(progress, t)
        t = self.entrance(t)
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
