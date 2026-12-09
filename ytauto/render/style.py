"""Per-category visual identity.

Every category gets its own accent pair, animated backdrop, entrance physics
and scene transitions, so a story or a news brief does not read as the same
code explainer with a different script.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..logging_utils import get_logger

log = get_logger("ytauto.render.style")


@dataclass(frozen=True)
class VisualStyle:
    key: str
    accent: str
    accent2: str
    backdrop: str
    transitions: tuple[str, ...]
    spring: float = 1.9
    rise: float = 22.0
    stagger: float = 0.42
    camera_zoom: float = 0.055
    glow: str = "#0E7490"
    chrome: str = "rail"

    def cycle_transition(self, index: int) -> str:
        return self.transitions[index % len(self.transitions)]


DEFAULT_STYLE = VisualStyle(
    key="explainer",
    accent="#22D3EE",
    accent2="#A78BFA",
    backdrop="grid",
    transitions=("fade", "smoothleft", "smoothup", "circleopen"),
)

STYLES: dict[str, VisualStyle] = {
    "explainer": DEFAULT_STYLE,
    "tutorial": VisualStyle(
        key="tutorial",
        accent="#34D399",
        accent2="#22D3EE",
        backdrop="terminal",
        transitions=("slideleft", "smoothup", "fade"),
        spring=2.4,
        rise=28.0,
        stagger=0.36,
        glow="#065F46",
        chrome="ticks",
    ),
    "review": VisualStyle(
        key="review",
        accent="#FBBF24",
        accent2="#22D3EE",
        backdrop="meter",
        transitions=("smoothleft", "fade", "circleopen"),
        spring=1.7,
        rise=18.0,
        glow="#78350F",
        chrome="rail",
    ),
    "comparison": VisualStyle(
        key="comparison",
        accent="#F472B6",
        accent2="#22D3EE",
        backdrop="split",
        transitions=("slideleft", "slideright", "fade"),
        spring=1.8,
        rise=26.0,
        glow="#831843",
        chrome="ticks",
    ),
    "news": VisualStyle(
        key="news",
        accent="#60A5FA",
        accent2="#F472B6",
        backdrop="ticker",
        transitions=("smoothleft", "wipeleft", "fade"),
        spring=2.2,
        rise=24.0,
        stagger=0.32,
        glow="#1E3A8A",
        chrome="ticks",
    ),
    "story": VisualStyle(
        key="story",
        accent="#F59E0B",
        accent2="#A78BFA",
        backdrop="aurora",
        transitions=("fade", "dissolve", "smoothup"),
        spring=1.3,
        rise=34.0,
        stagger=0.5,
        camera_zoom=0.075,
        glow="#7C2D12",
        chrome="quiet",
    ),
    "research": VisualStyle(
        key="research",
        accent="#38BDF8",
        accent2="#34D399",
        backdrop="blueprint",
        transitions=("fade", "smoothleft", "smoothup"),
        spring=1.6,
        rise=20.0,
        glow="#0C4A6E",
        chrome="rail",
    ),
    "security": VisualStyle(
        key="security",
        accent="#F87171",
        accent2="#22D3EE",
        backdrop="scan",
        transitions=("wipeleft", "smoothleft", "fade"),
        spring=2.0,
        rise=22.0,
        stagger=0.3,
        glow="#7F1D1D",
        chrome="ticks",
    ),
    "career": VisualStyle(
        key="career",
        accent="#A78BFA",
        accent2="#34D399",
        backdrop="mesh",
        transitions=("smoothup", "fade", "circleopen"),
        spring=1.8,
        rise=26.0,
        glow="#4C1D95",
        chrome="rail",
    ),
}


def style_for(key: str | None) -> VisualStyle:
    if key and key in STYLES:
        return STYLES[key]
    if key:
        log.warning("unknown visual style %r, using the explainer style", key)
    return DEFAULT_STYLE
