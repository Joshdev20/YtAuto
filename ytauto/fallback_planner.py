"""Offline planner used when no LLM is configured or every provider fails.

It never invents facts. With a pasted script it keeps the creator's narration and
derives on-screen bullets. With only a topic it produces a structural overview
and says so in the notes.
"""

from __future__ import annotations

import re

from .config import VideoSpec
from .planner import _key_phrases, split_script
from .scene import Diagram, DiagramEdge, DiagramNode, Plan, Scene, normalise_plan


def _topic_phrase(topic: str) -> str:
    topic = re.sub(r"\s+", " ", topic).strip().rstrip(".")
    return topic or "this system"


def build_fallback_plan(spec: VideoSpec) -> Plan:
    if spec.script:
        plan = _script_plan(spec)
    else:
        plan = _topic_plan(spec)
    plan.notes.append("Generated with the offline planner (no LLM available).")
    return normalise_plan(
        plan, fmt=spec.fmt, target_seconds=spec.target_seconds,
        use_stock=spec.use_stock_footage,
    )


def _script_plan(spec: VideoSpec) -> Plan:
    beats = split_script(spec.script, fmt=spec.fmt)
    scenes: list[Scene] = []
    for index, beat in enumerate(beats):
        first_sentence = re.split(r"(?<=[.!?])\s+", beat)[0]
        scenes.append(
            Scene(
                kind="title" if index == 0 else "bullets",
                heading=first_sentence[:58].rstrip("."),
                narration=beat,
                bullets=_key_phrases(beat, limit=4 if index else 3),
            )
        )
    if scenes:
        scenes[0].kind = "title"
        scenes.append(
            Scene(
                kind="outro",
                heading="Recap",
                narration="That is the full walkthrough. Reuse the pieces that fit your own stack.",
                bullets=[s.heading for s in scenes[1:4] if s.heading],
            )
        )
    return Plan(
        title=(spec.topic or "Technical explainer")[:90],
        source="script",
        scenes=scenes,
    )


def _topic_plan(spec: VideoSpec) -> Plan:
    topic = _topic_phrase(spec.topic)
    scenes: list[Scene] = [
        Scene(
            kind="title",
            heading=topic.upper()[:58],
            narration=f"{topic}. This is a structural overview of how it fits together.",
            caption="A structural overview",
        ),
        Scene(
            kind="section",
            heading="The problem it solves",
            narration=(
                f"Before {topic}, teams had to coordinate the moving parts by hand. "
                "The hard part is keeping every step consistent."
            ),
            caption="Coordination is the hard part",
        ),
        Scene(
            kind="bullets",
            heading=f"What {topic} gives you",
            narration=(
                f"{topic} gives you one place to describe the work, one place to run it, "
                "and one place to see what happened."
            ),
            bullets=[
                "A single description of the work",
                "A repeatable way to run it",
                "Observable results you can inspect",
                "Clear boundaries between parts",
            ],
        ),
        Scene(
            kind="diagram",
            heading="How the pieces connect",
            narration=(
                f"Here is the shape of a {topic} system: a request comes in, the core "
                "does the work, and the result goes out."
            ),
            diagram=Diagram(
                direction="lr",
                nodes=[
                    DiagramNode(id="in", label="Input", kind="client"),
                    DiagramNode(id="core", label=topic[:22] or "Core", kind="service", note="your logic"),
                    DiagramNode(id="store", label="State", kind="db"),
                    DiagramNode(id="out", label="Output", kind="file"),
                ],
                edges=[
                    DiagramEdge(source="in", target="core", label="request"),
                    DiagramEdge(source="core", target="store", label="read/write"),
                    DiagramEdge(source="core", target="out", label="result"),
                ],
            ),
        ),
        Scene(
            kind="bullets",
            heading="Where to start",
            narration=(
                "Start with the smallest path that produces a result end to end. "
                "Then add the pieces you actually need."
            ),
            bullets=[
                "Build the smallest end-to-end path",
                "Add one boundary at a time",
                "Measure before optimising",
                "Document the failure modes",
            ],
        ),
        Scene(
            kind="outro",
            heading="Recap",
            narration=f"That is the structure behind {topic}. Take the smallest path first.",
            bullets=["One description", "One execution path", "Observable results"],
        ),
    ]
    return Plan(title=topic[:90], source="fallback", scenes=scenes)
