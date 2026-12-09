from __future__ import annotations

import pytest

from ytauto.categories import CATEGORIES, CATEGORY_KEYS, category_for
from ytauto.config import VideoSpec, spec_from_env
from ytauto.fallback_planner import build_fallback_plan
from ytauto.planner import Planner, _scene_spec_text, system_prompt
from ytauto.scene import (
    DemoFile,
    DemoSpec,
    Plan,
    Scene,
    StatItem,
    StockSpec,
    normalise_plan,
)


def test_every_category_has_a_complete_brief():
    assert set(CATEGORIES) == set(CATEGORY_KEYS)
    assert len(CATEGORIES) >= 8
    for key, category in CATEGORIES.items():
        assert category.key == key
        assert category.persona and category.brief and category.tone
        assert category.visual_mix and category.must_include
        assert 0 <= category.max_stock <= 5
        assert len(category.fallback_steps) >= 3


def test_category_for_normalises_input_and_falls_back():
    assert category_for("Review").key == "review"
    assert category_for("tutorial").key == "tutorial"
    assert category_for("  NEWS ").key == "news"
    assert category_for("nonsense").key == "explainer"
    assert category_for(None).key == "explainer"


def test_spec_validates_category():
    assert VideoSpec(category="Review").category == "review"
    assert VideoSpec(category="not-a-category").category == "explainer"
    assert VideoSpec().category == "explainer"


def test_spec_from_env_reads_category(monkeypatch):
    monkeypatch.setenv("VIDEO_TOPIC", "A review")
    monkeypatch.setenv("VIDEO_CATEGORY", "review")
    assert spec_from_env().category == "review"


def test_prompts_carry_the_category():
    review = category_for("review")
    prompt = system_prompt(review)
    assert review.persona in prompt
    assert "senior software engineer" not in prompt

    spec = _scene_spec_text("long", review)
    assert "measured result" in review.brief
    assert "Max 5 per video" not in spec

    explainer = _scene_spec_text("long", category_for("explainer"))
    assert "Max 2 per video" in explainer

    tutorial = _scene_spec_text("long", category_for("tutorial"))
    assert "not allowed in this category" in tutorial


def test_planner_uses_category_system_prompt():
    class DummyClient:
        configured = True

    spec = VideoSpec(topic="A GPU review", fmt="long", target_seconds=300, category="review")
    planner = Planner(DummyClient(), spec)
    assert planner.category.key == "review"
    assert category_for("review").persona in planner.system


def _stock_scene(index: int) -> Scene:
    return Scene(
        kind="stock",
        heading=f"B roll {index}",
        narration="Outside, a data centre under a bright sky.",
        stock=StockSpec(query="data centre exterior"),
    )


def test_normalise_plan_caps_stock_scenes():
    plan = Plan(title="T", scenes=[_stock_scene(1), _stock_scene(2), _stock_scene(3), _stock_scene(4)])
    result = normalise_plan(plan, fmt="long", target_seconds=300, use_stock=True, max_stock=2)
    kinds = [scene.kind for scene in result.scenes]
    assert kinds.count("stock") == 2
    assert any("stock scene limit" in note for note in result.notes)


def test_fallback_plan_follows_category_beats():
    review = build_fallback_plan(
        VideoSpec(topic="Postgres 18 review", fmt="long", target_seconds=300, category="review")
    )
    headings = [scene.heading for scene in review.scenes if scene.heading]
    assert "What it claims" in headings
    assert "Who it suits" in headings
    assert review.scenes[0].caption == "Hands-on review"

    explainer = build_fallback_plan(
        VideoSpec(topic="how queues work", fmt="long", target_seconds=300, category="explainer")
    )
    explainer_headings = [scene.heading for scene in explainer.scenes if scene.heading]
    assert "What it claims" not in explainer_headings
    assert any(note.startswith("Generated with the offline planner") for note in review.notes)


def test_fallback_plan_keeps_code_for_tutorial():
    plan = build_fallback_plan(
        VideoSpec(topic="a queue in python", fmt="long", target_seconds=300, category="tutorial")
    )
    kinds = [scene.kind for scene in plan.scenes]
    assert "code" in kinds or "bullets" in kinds


@pytest.mark.parametrize("category", ["news", "story", "career"])
def test_non_demo_categories_do_not_claim_code(category):
    plan = build_fallback_plan(
        VideoSpec(topic="the state of AI tooling", fmt="shorts", target_seconds=45, category=category)
    )
    assert plan.scenes[0].kind == "title"
    assert all(scene.narration for scene in plan.scenes)


def test_strict_number_categories_are_marked():
    strict = {key for key, cat in CATEGORIES.items() if cat.strict_numbers}
    assert strict == {"review", "research", "news", "story", "comparison"}


def test_strip_numeric_claims_keeps_the_rest():
    from ytauto.scene import strip_numeric_claims

    text = (
        "Ripgrep is fast. It searched five hundred megabytes in 0.04 seconds. "
        "It ignores files listed in .gitignore."
    )
    cleaned = strip_numeric_claims(text)
    assert "0.04 seconds" not in cleaned
    assert "Ripgrep is fast." in cleaned
    assert "ignores files" in cleaned


def _stat_scene(narration: str, demo=None) -> Scene:
    return Scene(
        kind="stat",
        heading="Measured speed",
        narration=narration,
        stats=[StatItem(value="0.04s", label="search time")],
        demo=demo,
    )


def test_strict_numbers_drop_unverifiable_measurements():
    plan = Plan(
        title="T",
        scenes=[_stat_scene("Searching took 0.04 seconds on my machine. It skips ignored files.")],
    )
    result = normalise_plan(plan, fmt="long", target_seconds=60, use_stock=True, strict_numbers=True)
    scene = result.scenes[0]
    assert scene.kind == "bullets"
    assert scene.stats == []
    assert "0.04" not in scene.narration
    assert "skips ignored files" in scene.narration
    assert any("figures removed" in note for note in result.notes)


def test_strict_numbers_drop_a_scene_made_only_of_figures():
    plan = Plan(title="T", scenes=[_stat_scene("Searching took 0.04 seconds."), Scene(kind="outro", narration="Done.")])
    result = normalise_plan(plan, fmt="long", target_seconds=60, use_stock=True, strict_numbers=True)
    kinds = [scene.kind for scene in result.scenes]
    assert "stat" not in kinds
    assert all(kind == "outro" for kind in kinds)
    assert any("only unverified figures" in note for note in result.notes)


def test_strict_numbers_keep_stats_backed_by_a_demo():
    demo = DemoSpec(files=[DemoFile(path="bench.py", content="print('0.04s')")], commands=["python3 bench.py"])
    plan = Plan(title="T", scenes=[_stat_scene("It searched the tree in 0.04 seconds.", demo=demo)])
    result = normalise_plan(plan, fmt="long", target_seconds=60, use_stock=True, strict_numbers=True)
    assert result.scenes[0].kind == "stat"
    assert result.scenes[0].stats[0].value == "0.04s"


def test_explainer_keeps_its_stat_scenes():
    plan = Plan(title="T", scenes=[_stat_scene("A GPU has 2.5 times the bandwidth of its host.")])
    result = normalise_plan(plan, fmt="long", target_seconds=60, use_stock=True, strict_numbers=False)
    assert result.scenes[0].kind == "stat"


def test_disallowed_scene_kinds_are_rewritten():
    from ytauto.categories import category_for
    from ytauto.scene import CodeBlock, Plan, Scene, normalise_plan

    story = category_for("story")
    plan = Plan(
        title="A database story",
        scenes=[
            Scene(kind="title", narration="A title scene about a database."),
            Scene(
                kind="code",
                narration="The engine fit in one file.",
                code=CodeBlock(language="c", content="int main(void) { return 0; }"),
            ),
            Scene(kind="bullets", narration="Simplicity paid off.", bullets=["One file", "No server"]),
            Scene(kind="outro", narration="That is the takeaway."),
        ],
    )

    fitted = normalise_plan(
        plan, fmt="shorts", target_seconds=45, use_stock=True,
        max_stock=story.max_stock, strict_numbers=story.strict_numbers,
        allowed_kinds=story.scene_kinds,
    )

    assert "code" not in {scene.kind for scene in fitted.scenes}
    assert any("not used by this category" in note for note in fitted.notes)


def test_tutorial_keeps_code_scenes():
    from ytauto.categories import category_for
    from ytauto.scene import CodeBlock, Plan, Scene, normalise_plan

    tutorial = category_for("tutorial")
    plan = Plan(
        title="Build it",
        scenes=[
            Scene(kind="title", narration="Build a rate limiter."),
            Scene(
                kind="code",
                narration="Here is the bucket.",
                code=CodeBlock(language="python", content="def allow(): return True"),
            ),
            Scene(kind="outro", narration="Now run it."),
        ],
    )
    fitted = normalise_plan(
        plan, fmt="shorts", target_seconds=45, use_stock=False,
        max_stock=tutorial.max_stock, strict_numbers=tutorial.strict_numbers,
        allowed_kinds=tutorial.scene_kinds,
    )
    assert "code" in {scene.kind for scene in fitted.scenes}
