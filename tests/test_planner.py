from __future__ import annotations

import pytest

from ytauto.categories import CATEGORY_KEYS, category_for
from ytauto.config import VideoSpec
from ytauto.fallback_planner import build_fallback_plan
from ytauto.planner import _key_phrases, derive_title, split_script
from ytauto.scene import Plan, Scene, normalise_plan


def test_split_script_respects_sentence_boundaries():
    script = (
        "A queue decouples producers from consumers. Producers push work and move on. "
        "Consumers pull at their own pace. When traffic spikes the queue absorbs it. "
        "When traffic drops the queue drains slowly. Retries become cheap because the work "
        "is already stored. Monitoring the depth tells you whether you are falling behind. "
        "That single number is the health signal you want on a dashboard."
    )
    beats = split_script(script, fmt="long")
    assert len(beats) >= 2
    assert all(beat.endswith(".") for beat in beats)
    assert " ".join(beats) == script


def test_split_script_short_mode_is_shorter():
    script = ". ".join(f"This is sentence number {i}" for i in range(1, 9)) + "."
    short = split_script(script, fmt="shorts")
    long = split_script(script, fmt="long")
    assert len(short) >= len(long)


def test_derive_title_uses_topic():
    assert derive_title("some script here", "Vector databases") == "Vector databases"


def test_key_phrases_returns_short_items():
    phrases = _key_phrases("Docker builds layered images and shares the host kernel.")
    assert phrases
    assert all(len(item.split()) <= 4 for item in phrases)


def test_normalise_downgrades_terminal_without_demo():
    plan = Plan(scenes=[Scene(kind="terminal", narration="Run the command.")])
    out = normalise_plan(plan, fmt="long", target_seconds=60, use_stock=False)
    assert out.scenes[0].kind in ("bullets", "code")


def test_normalise_downgrades_stock_when_disabled():
    plan = Plan(scenes=[Scene(kind="stock", narration="Footage.", stock={"query": "servers"})])
    out = normalise_plan(plan, fmt="long", target_seconds=60, use_stock=False)
    assert out.scenes[0].kind == "bullets"


def test_normalise_drops_empty_narration():
    plan = Plan(scenes=[
        Scene(kind="bullets", narration="", bullets=["a", "b"]),
        Scene(kind="bullets", narration="Keep me.", bullets=["a", "b"]),
        Scene(kind="bullets", narration="And me.", bullets=["a", "b"]),
    ])
    out = normalise_plan(plan, fmt="long", target_seconds=60, use_stock=False)
    assert [scene.narration for scene in out.scenes] == ["Keep me.", "And me."]


def test_normalise_adds_outro_for_single_scene():
    plan = Plan(scenes=[Scene(kind="title", narration="One scene only.")])
    out = normalise_plan(plan, fmt="shorts", target_seconds=30, use_stock=False)
    assert len(out.scenes) == 2
    assert out.scenes[-1].kind == "outro"


def test_offline_planner_produces_renderable_plan():
    spec = VideoSpec(topic="How vector databases work", fmt="shorts", target_seconds=40,
                     use_stock_footage=False)
    plan = build_fallback_plan(spec)
    assert plan.scenes
    assert plan.scenes[0].kind == "title"
    assert all(scene.narration for scene in plan.scenes)
    assert "How vector databases work" in plan.scenes[0].narration
    kinds = {scene.kind for scene in plan.scenes}
    assert "diagram" in kinds


def test_offline_planner_keeps_script_narration():
    script = "A queue absorbs bursts. Consumers pull at their own pace. This keeps latency stable."
    spec = VideoSpec(script=script, fmt="long", target_seconds=60, use_stock_footage=False)
    plan = build_fallback_plan(spec)
    joined = " ".join(scene.narration for scene in plan.scenes)
    assert "Consumers pull at their own pace." in joined


def test_narration_is_trimmed():
    long_text = " ".join(["word"] * 200)
    plan = Plan(scenes=[Scene(kind="bullets", narration=long_text, bullets=["a", "b"])])
    out = normalise_plan(plan, fmt="long", target_seconds=60, use_stock=False)
    assert len(out.scenes[0].narration.split()) <= 110


@pytest.mark.parametrize("category_key", list(CATEGORY_KEYS))
def test_all_prompts_format(category_key):
    from ytauto.planner import (
        OUTLINE_PROMPT,
        SCRIPT_PROMPT,
        SHORT_PROMPT,
        _scene_spec_text,
        _section_prompt,
    )

    category = category_for(category_key)
    OUTLINE_PROMPT.format(minutes=8, topic="queues", count=5,
                          category=category.prompt_block("long"))
    SHORT_PROMPT.format(seconds=45, topic="queues", count=6,
                        category=category.prompt_block("shorts"),
                        must_include=category.must_include,
                        scene_spec=_scene_spec_text("shorts", category))
    SCRIPT_PROMPT.format(beats="1. hello", fmt="long", count=1,
                         category=category.prompt_block("long"),
                         scene_spec=_scene_spec_text("long", category))
    _section_prompt({"heading": "h", "goal": "g"}, 0, 3, 2, "long", "queues", category)


class _StubClient:
    configured = True

    def __init__(self, payload):
        self.payload = payload
        self.prompts: list[str] = []

    def describe(self):
        return "stub"

    def complete(self, system, user, **kwargs):
        self.prompts.append(user)
        return self.payload


def test_short_plan_from_stub_llm():
    import json

    from ytauto.planner import Planner

    payload = json.dumps({
        "title": "How queues work",
        "subtitle": "Backpressure",
        "scenes": [
            {"kind": "title", "heading": "Queues", "narration": "A queue absorbs spikes."},
            {"kind": "bullets", "heading": "Why", "narration": "It decouples both sides.",
             "bullets": ["Absorb spikes", "Decouple", "Retry"]},
            {"kind": "diagram", "heading": "Flow", "narration": "Producer to queue to consumer.",
             "diagram": {"nodes": [{"id": "a", "label": "P"}, {"id": "b", "label": "Q"}],
                         "edges": [{"source": "a", "target": "b"}]}},
            {"kind": "outro", "heading": "Recap", "narration": "Start with depth.",
             "bullets": ["Absorb", "Decouple", "Watch depth"]},
        ],
    })
    spec = VideoSpec(topic="How queues work", fmt="shorts", target_seconds=40,
                     use_stock_footage=False)
    client = _StubClient(payload)
    plan = Planner(client, spec).build()
    assert plan.title == "How queues work"
    assert len(plan.scenes) >= 3
    assert any(scene.kind == "diagram" for scene in plan.scenes)


def test_script_plan_keeps_creator_words():
    import json

    from ytauto.planner import Planner

    script = ("A queue decouples producers. Consumers pull at their own pace. "
              "Depth is the health signal. Retries become cheap. "
              "When traffic drops the queue drains. That is the whole idea.")
    payload = json.dumps({"scenes": [
        {"kind": "bullets", "heading": "Queue", "narration": "ignored", "bullets": ["a", "b"]},
        {"kind": "bullets", "heading": "Pace", "narration": "ignored", "bullets": ["a", "b"]},
        {"kind": "bullets", "heading": "Depth", "narration": "ignored", "bullets": ["a", "b"]},
        {"kind": "bullets", "heading": "Retries", "narration": "ignored", "bullets": ["a", "b"]},
        {"kind": "bullets", "heading": "Drain", "narration": "ignored", "bullets": ["a", "b"]},
        {"kind": "bullets", "heading": "Idea", "narration": "ignored", "bullets": ["a", "b"]},
    ]})
    spec = VideoSpec(script=script, fmt="long", target_seconds=60, use_stock_footage=False)
    plan = Planner(_StubClient(payload), spec).build()
    joined = " ".join(scene.narration for scene in plan.scenes)
    for sentence in ("A queue decouples producers.", "Depth is the health signal."):
        assert sentence in joined


def test_script_plan_uses_matching_demos():
    from ytauto.fallback_planner import build_fallback_plan

    script = (
        "A decorator wraps another function. "
        "The wrapper closes over the original function. "
        "Generators produce values lazily. "
        "A bounded queue keeps the producer honest."
    )
    plan = build_fallback_plan(
        VideoSpec(script=script, fmt="shorts", target_seconds=15, use_stock_footage=False)
    )
    kinds = [scene.kind for scene in plan.scenes]
    assert "code" in kinds
    assert kinds[0] == "title"
    assert plan.title == "A decorator wraps another function"
    code_scenes = [scene for scene in plan.scenes if scene.kind == "code"]
    assert all(scene.code and scene.code.content for scene in code_scenes)
    for scene in code_scenes:
        assert scene.narration in script


def test_fit_duration_trims_an_over_budget_plan():
    from ytauto.planner import fit_duration
    from ytauto.scene import Plan, Scene

    scenes = [Scene(kind="title", narration=" ".join(["word"] * 40))]
    scenes += [
        Scene(kind="code", narration=("This line explains the step. " * 8).strip())
        for _ in range(12)
    ]
    scenes.append(Scene(kind="outro", narration=" ".join(["word"] * 30)))
    plan = Plan(title="T", scenes=scenes)
    original = plan.total_words

    fitted = fit_duration(plan, target_seconds=45, speed=0.9)

    assert fitted.total_words < original
    assert fitted.total_words <= 45 * 2.55 * 0.9 * 1.2
    assert fitted.scenes[-1].kind == "outro"
    assert all(scene.narration.strip() for scene in fitted.scenes)
    assert len(fitted.scenes) <= len(scenes)


def test_fit_duration_leaves_a_short_plan_alone():
    from ytauto.planner import fit_duration
    from ytauto.scene import Plan, Scene

    plan = Plan(title="T", scenes=[Scene(kind="title", narration="A short plan that already fits.")])
    fitted = fit_duration(plan, target_seconds=60, speed=0.9)
    assert fitted.total_words == plan.total_words


def test_stray_scene_entries_are_ignored():
    from ytauto.planner import scenes_from

    data = {
        "scenes": [
            {"kind": "title", "heading": "Rate limiting", "narration": "Start here."},
            "stock",
            {"kind": "bullets", "narration": "Two short points.", "bullets": ["One", "Two"]},
            {"kind": "not-a-kind", "narration": "bad"},
        ]
    }
    scenes = scenes_from(data)
    assert [scene.kind for scene in scenes] == ["title", "bullets"]
