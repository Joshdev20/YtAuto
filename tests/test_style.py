from pathlib import Path

import pytest
from PIL import Image

from ytauto.categories import CATEGORY_KEYS
from ytauto.render import backdrops
from ytauto.render.style import DEFAULT_STYLE, STYLES, style_for
from ytauto.theme import Theme

FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"


def test_every_category_has_a_style():
    for key in CATEGORY_KEYS:
        assert key in STYLES, key
        assert style_for(key).key == key


def test_unknown_style_falls_back_to_explainer():
    assert style_for("no-such-category") is DEFAULT_STYLE
    assert style_for(None) is DEFAULT_STYLE


def test_styles_are_visually_distinct():
    accents = {style.accent for style in STYLES.values()}
    backdrops_used = {style.backdrop for style in STYLES.values()}
    assert len(accents) >= 7
    assert len(backdrops_used) == len(STYLES)


def test_style_transitions_are_valid_xfade_names():
    known = {
        "fade", "dissolve", "smoothleft", "smoothright", "smoothup", "slideleft",
        "slideright", "wipeleft", "wiperight", "circleopen",
    }
    for style in STYLES.values():
        assert style.transitions
        assert set(style.transitions) <= known, style.key
        assert style.cycle_transition(len(style.transitions)) == style.transitions[0]


def test_theme_uses_category_accents():
    theme = Theme(1280, 720, FONTS, style=style_for("security"))
    assert theme.palette.accent == STYLES["security"].accent
    assert theme.style.backdrop == "scan"


@pytest.mark.parametrize("key", list(STYLES))
def test_each_backdrop_animates_and_paints(key):
    theme = Theme(640, 360, FONTS, style=STYLES[key])
    first = Image.new("RGBA", (640, 360), (5, 8, 12, 255))
    second = first.copy()
    backdrops.draw(first, theme, 0.1, 0.5, 1)
    backdrops.draw(second, theme, 0.6, 4.2, 1)
    assert first.tobytes() != Image.new("RGBA", (640, 360), (5, 8, 12, 255)).tobytes()
    assert first.tobytes() != second.tobytes()
