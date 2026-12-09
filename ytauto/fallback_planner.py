"""Offline planner used when no LLM is configured or every provider fails.

It never invents facts. With a pasted script it keeps the creator's narration and
derives on-screen bullets. With only a topic it produces a structural overview
and says so in the notes.
"""

from __future__ import annotations

import re

from .categories import Category, category_for
from .config import VideoSpec
from .demos import Demo, find_demos
from .planner import _key_phrases, split_script
from .scene import (
    CodeBlock,
    DemoFile,
    DemoSpec,
    Diagram,
    DiagramEdge,
    DiagramNode,
    Plan,
    Scene,
    TerminalBlock,
    normalise_plan,
)


def _short_title(text: str, limit: int = 64) -> str:
    text = re.sub(r"\s+", " ", text).strip().rstrip(".")
    clause = re.split(r"[,;:]", text)[0].strip()
    if 24 <= len(clause) <= limit:
        return clause
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",;:")


def _heading_from(sentence: str, limit: int = 58) -> str:
    sentence = sentence.strip().rstrip(".")
    if len(sentence) <= limit:
        return sentence
    return sentence[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def _topic_phrase(topic: str) -> str:
    topic = re.sub(r"\s+", " ", topic).strip().rstrip(".")
    return topic or "this system"


def build_fallback_plan(spec: VideoSpec) -> Plan:
    if spec.script:
        plan = _script_plan(spec)
    else:
        plan = _topic_plan(spec)
    plan.notes.append(
        f"Generated with the offline planner (no LLM available) for the "
        f"{category_for(spec.category).label.lower()} category."
    )
    normalised = normalise_plan(
        plan, fmt=spec.fmt, target_seconds=spec.target_seconds,
        use_stock=spec.use_stock_footage,
        max_stock=category_for(spec.category).max_stock,
        strict_numbers=category_for(spec.category).strict_numbers,
        allowed_kinds=category_for(spec.category).scene_kinds,
    )
    estimated = normalised.total_words / 2.6
    if estimated < spec.target_seconds * 0.65:
        normalised.notes.append(
            f"offline plan covers about {int(estimated)}s of the {spec.target_seconds}s target; "
            "add GROQ_API_KEY for a full-length script"
        )
    return normalised


def scene_for_beat(
    beat: str,
    index: int,
    shown_code: set[str],
    shown_terminal: set[str],
) -> Scene:
    """Build a scene for one script beat, reusing a demo when the beat names one."""
    first_sentence = re.split(r"(?<=[.!?])\s+", beat)[0]
    kind = "title" if index == 0 else "bullets"
    extra: dict = {}
    if index:
        matches = find_demos(beat, limit=1, strict=True)
        if matches:
            demo = matches[0]
            if demo.key not in shown_code:
                shown_code.add(demo.key)
                kind = "code"
                extra = {
                    "code": CodeBlock(
                        language="python",
                        filename=demo.filename,
                        content=demo.code,
                        highlight_lines=list(demo.highlight),
                    ),
                    "caption": "A complete, runnable example",
                }
            elif demo.key not in shown_terminal:
                shown_terminal.add(demo.key)
                kind = "terminal"
                extra = {
                    "demo": DemoSpec(
                        files=[DemoFile(path=demo.filename, content=demo.code)],
                        commands=[demo.command],
                    ),
                    "terminal": TerminalBlock(command=demo.command, cwd="~/demo"),
                }
    return Scene(
        kind=kind,
        heading=_heading_from(first_sentence),
        narration=beat,
        bullets=_key_phrases(beat, limit=4 if index else 3),
        **extra,
    )


def _script_plan(spec: VideoSpec) -> Plan:
    beats = split_script(spec.script, fmt=spec.fmt)
    shown_code: set[str] = set()
    shown_terminal: set[str] = set()
    scenes = [scene_for_beat(beat, index, shown_code, shown_terminal) for index, beat in enumerate(beats)]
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
    title = spec.topic
    if not title and beats:
        title = re.split(r"(?<=[.!?])\s+", beats[0])[0]
    return Plan(
        title=_short_title(title or "Technical explainer"),
        source="script",
        scenes=scenes,
    )


def _demo_scenes(demo: Demo) -> list[Scene]:
    return [
        Scene(
            kind="code",
            heading=demo.heading,
            narration=demo.code_narration,
            caption="A complete, runnable example",
            code=CodeBlock(
                language="python",
                filename=demo.filename,
                content=demo.code,
                highlight_lines=list(demo.highlight),
            ),
        ),
        Scene(
            kind="terminal",
            heading="Run it",
            narration=demo.run_narration,
            demo=DemoSpec(
                files=[DemoFile(path=demo.filename, content=demo.code)],
                commands=[demo.command],
            ),
            terminal=TerminalBlock(command=demo.command, cwd="~/demo"),
        ),
    ]


def _demo_diagram(demo: Demo) -> Diagram:
    nodes = [DiagramNode(id=node_id, label=label, kind=kind) for node_id, label, kind in demo.flow]
    edges = [
        DiagramEdge(source=first[0], target=second[0])
        for first, second in zip(demo.flow, demo.flow[1:])
    ]
    return Diagram(direction="lr", nodes=nodes, edges=edges)


def _demo_plan(spec: VideoSpec, topic: str, demos: list[Demo]) -> Plan:
    scenes: list[Scene] = [
        Scene(
            kind="title",
            heading=topic.upper()[:58],
            narration=f"{topic}. We will look at the mechanism, then run the code that shows it.",
            caption="Explained with running code",
        )
    ]
    if len(demos) > 1:
        scenes.append(
            Scene(
                kind="section",
                heading="What we will cover",
                narration=(
                    "Three small programs, each one runnable on its own. "
                    + " Then ".join(demo.heading.rstrip(".") for demo in demos)
                    + "."
                ),
                caption="Small programs, real output",
            )
        )
    for demo in demos:
        scenes.extend(_demo_scenes(demo))
    primary = demos[0]
    scenes.append(
        Scene(
            kind="diagram",
            heading="How the pieces connect",
            narration=primary.flow_narration,
            diagram=_demo_diagram(primary),
        )
    )
    scenes.append(
        Scene(
            kind="bullets",
            heading="What to remember",
            narration="Three things are worth keeping from this walkthrough.",
            bullets=list(primary.bullets),
        )
    )
    scenes.append(
        Scene(
            kind="outro",
            heading="Recap",
            narration=f"That is how {topic} works in practice. Run the example yourself before you trust it.",
            bullets=[demo.heading for demo in demos],
        )
    )
    return Plan(title=topic[:90], source="fallback", scenes=scenes)


DEMO_CATEGORIES = {"explainer", "tutorial", "research", "security"}


def _generic_diagram_scene(topic: str) -> Scene:
    return Scene(
        kind="diagram",
        heading="How the pieces connect",
        narration=(
            "Here is the shape of the system: something makes a request, the core "
            "does the work, the state is kept, and the result goes out."
        ),
        diagram=Diagram(
            direction="lr",
            nodes=[
                DiagramNode(id="in", label="Request", kind="client"),
                DiagramNode(id="core", label="Core", kind="service", note="your logic"),
                DiagramNode(id="store", label="State", kind="db"),
                DiagramNode(id="out", label="Result", kind="file"),
            ],
            edges=[
                DiagramEdge(source="in", target="core"),
                DiagramEdge(source="core", target="store", label="read/write"),
                DiagramEdge(source="core", target="out"),
            ],
        ),
    )


def _category_plan(spec: VideoSpec, category: Category) -> Plan:
    """Offline structural plan shaped by the category's own beats.

    It only states what the beat promises; no facts, numbers or quotes are
    invented, which is why every narration line is generic framing.
    """
    topic = _topic_phrase(spec.topic)
    scenes: list[Scene] = [
        Scene(
            kind="title",
            heading=topic.upper()[:58],
            narration=f"{topic}. Here is the shape of the {category.label.lower()}, beat by beat.",
            caption=category.label,
        )
    ]
    for index, (heading, narration) in enumerate(category.fallback_steps):
        beat = f"{heading}. {narration}"
        scenes.append(
            Scene(
                kind="bullets",
                heading=heading,
                narration=beat,
                bullets=_key_phrases(beat, limit=4) or [heading],
            )
        )
        if index == 1 and category.key != "career":
            scenes.append(_generic_diagram_scene(topic))
    scenes.append(
        Scene(
            kind="outro",
            heading="Recap",
            narration=f"That is the outline for {topic}. Fill each beat with the specifics you can verify.",
            bullets=[heading for heading, _ in category.fallback_steps][:3],
        )
    )
    return Plan(title=topic[:90], source="fallback", scenes=scenes)


def _topic_plan(spec: VideoSpec) -> Plan:
    topic = _topic_phrase(spec.topic)
    category = category_for(spec.category)
    demos = find_demos(spec.topic, limit=3 if spec.fmt == "long" else 1)
    if demos and category.key in DEMO_CATEGORIES:
        return _demo_plan(spec, topic, demos)
    if category.key != "explainer":
        return _category_plan(spec, category)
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
