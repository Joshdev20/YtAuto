"""Scene data model, validation and normalisation.

The planner (LLM or offline fallback) produces JSON that is validated here.
Anything that cannot be rendered honestly is downgraded rather than faked: a
terminal scene without a real executable demo becomes a code/bullets scene, an
API scene without a real request becomes a diagram/bullets scene.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

SceneKind = Literal[
    "title",
    "section",
    "bullets",
    "stat",
    "code",
    "terminal",
    "diagram",
    "api",
    "browser",
    "stock",
    "outro",
]

KINDS: tuple[str, ...] = (
    "title",
    "section",
    "bullets",
    "stat",
    "code",
    "terminal",
    "diagram",
    "api",
    "browser",
    "stock",
    "outro",
)

MAX_CODE_LINES = 26


def strip_markup(text: str) -> str:
    """Remove markdown/emoji/URLs so the text can be spoken cleanly."""
    if not text:
        return ""
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"`([^`]*)`", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = re.sub(r"https?://\S+", "", text)
    text = re.sub(r"[*_#>]+", "", text)
    text = re.sub(r"[\U0001F300-\U0001FAFF\u2600-\u27BF\uFE0F]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


class CodeBlock(BaseModel):
    language: str = "text"
    filename: str | None = None
    content: str = ""
    highlight_lines: list[int] = Field(default_factory=list)
    show_line_numbers: bool = True

    @field_validator("content")
    @classmethod
    def _trim_code(cls, value: str) -> str:
        value = value.replace("\r\n", "\n").replace("\r", "\n")
        value = value.strip("\n")
        lines = value.split("\n")
        if len(lines) > MAX_CODE_LINES:
            lines = lines[:MAX_CODE_LINES]
        return "\n".join(line.rstrip() for line in lines)


class TerminalLine(BaseModel):
    text: str
    kind: Literal["out", "err", "ok", "dim", "cmd"] = "out"


class TerminalBlock(BaseModel):
    command: str = ""
    cwd: str | None = None
    lines: list[TerminalLine] = Field(default_factory=list)
    exit_code: int | None = None


class DiagramNode(BaseModel):
    id: str
    label: str
    kind: Literal[
        "service", "client", "db", "queue", "cache", "cloud", "api", "file", "user", "gateway"
    ] = "service"
    note: str | None = None


class DiagramEdge(BaseModel):
    source: str
    target: str
    label: str | None = None


class Diagram(BaseModel):
    nodes: list[DiagramNode] = Field(default_factory=list)
    edges: list[DiagramEdge] = Field(default_factory=list)
    direction: Literal["lr", "tb"] = "lr"


class HttpDemo(BaseModel):
    method: str = "GET"
    path: str = "/"
    headers: dict[str, str] = Field(default_factory=dict)
    body: Any = None
    response_status: int | None = None
    response_headers: dict[str, str] = Field(default_factory=dict)
    response_body: Any = None
    latency_ms: int | None = None

    @field_validator("method")
    @classmethod
    def _upper(cls, value: str) -> str:
        return (value or "GET").upper()


class BrowserBlock(BaseModel):
    type: Literal["heading", "text", "list", "code", "table", "badge", "input"] = "text"
    text: str | None = None
    items: list[str] = Field(default_factory=list)
    rows: list[list[str]] = Field(default_factory=list)
    language: str = "text"


class BrowserSpec(BaseModel):
    url: str = "https://example.dev"
    title: str | None = None
    blocks: list[BrowserBlock] = Field(default_factory=list)


class StockSpec(BaseModel):
    query: str = ""
    clip_id: int | None = None
    credit: str | None = None


class StatItem(BaseModel):
    value: str
    label: str
    note: str | None = None


class ServerSpec(BaseModel):
    command: str
    port: int = 8000
    ready_path: str = "/"
    startup_timeout: float = 15.0


class DemoFile(BaseModel):
    path: str
    content: str


class DemoSpec(BaseModel):
    files: list[DemoFile] = Field(default_factory=list)
    commands: list[str] = Field(default_factory=list)
    server: ServerSpec | None = None
    http: HttpDemo | None = None


class Scene(BaseModel):
    id: int = 0
    kind: SceneKind = "bullets"
    heading: str | None = None
    narration: str = ""
    caption: str | None = None
    bullets: list[str] = Field(default_factory=list)
    stats: list[StatItem] = Field(default_factory=list)
    code: CodeBlock | None = None
    terminal: TerminalBlock | None = None
    diagram: Diagram | None = None
    api: HttpDemo | None = None
    browser: BrowserSpec | None = None
    stock: StockSpec | None = None
    demo: DemoSpec | None = None
    duration: float | None = None

    # Populated by the pipeline / renderers.
    audio_path: str | None = None
    video_path: str | None = None

    @field_validator("narration")
    @classmethod
    def _clean_narration(cls, value: str) -> str:
        return strip_markup(value)

    @field_validator("bullets")
    @classmethod
    def _clean_bullets(cls, value: list[str]) -> list[str]:
        return [strip_markup(item)[:140] for item in value if strip_markup(item)][:5]

    @model_validator(mode="after")
    def _tidy(self) -> "Scene":
        if self.heading:
            self.heading = strip_markup(self.heading)[:90]
        if self.caption:
            self.caption = strip_markup(self.caption)[:120]
        if self.code:
            self.code.highlight_lines = [
                n for n in self.code.highlight_lines if 1 <= n <= len(self.code.content.split("\n"))
            ][:4]
        if self.diagram:
            ids = {node.id for node in self.diagram.nodes}
            self.diagram.edges = [
                edge for edge in self.diagram.edges if edge.source in ids and edge.target in ids
            ]
        return self

    @property
    def word_count(self) -> int:
        return len(self.narration.split())

    @property
    def kind_label(self) -> str:
        return {
            "title": "Title",
            "section": "Section",
            "bullets": "Key points",
            "stat": "Numbers",
            "code": "Code",
            "terminal": "Terminal",
            "diagram": "Architecture",
            "api": "API",
            "browser": "Browser",
            "stock": "Footage",
            "outro": "Recap",
        }.get(self.kind, self.kind)


class Plan(BaseModel):
    title: str = ""
    subtitle: str | None = None
    source: Literal["topic", "script", "fallback"] = "topic"
    format: Literal["shorts", "long"] = "long"
    target_seconds: int = 480
    scenes: list[Scene] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    credits: list[str] = Field(default_factory=list)

    @property
    def total_words(self) -> int:
        return sum(scene.word_count for scene in self.scenes)


MAX_BULLET_WORDS = 7


def _bullets_from_narration(scene: Scene) -> list[str]:
    """Derive short on-screen bullets from narration when the planner omitted them."""
    clauses = [
        clause.strip()
        for clause in re.split(r"(?<=[.!?;:])\s+|,\s+", scene.narration)
        if clause.strip()
    ]
    bullets: list[str] = []
    for clause in clauses:
        words = clause.split()
        if len(words) < 2:
            continue
        if len(words) > MAX_BULLET_WORDS:
            line = " ".join(words[:MAX_BULLET_WORDS]).rstrip(",;:") + "…"
        else:
            line = " ".join(words).rstrip(".,;:")
        bullets.append(line[:1].upper() + line[1:])
        if len(bullets) == 4:
            break
    if len(bullets) < 2:
        words = scene.narration.split()
        bullets = [
            " ".join(words[i : i + MAX_BULLET_WORDS]).rstrip(",;:") + ("…" if i + MAX_BULLET_WORDS < len(words) else "")
            for i in range(0, min(len(words), MAX_BULLET_WORDS * 3), MAX_BULLET_WORDS)
        ][:3]
    return [bullet for bullet in bullets if bullet][:4]


# A figure only counts as a claim when it carries a unit or a comparison.
NUMERIC_CLAIM = re.compile(
    r"\d[\d.,]*\s*(?:%|percent|times|x\b|ms\b|s\b|sec\b|seconds?\b|minutes?\b|"
    r"kb\b|mb\b|gb\b|tb\b|tokens?\b|cores?\b|threads?\b|million\b|billion\b|"
    r"thousand\b|users?\b|requests?\b)",
    re.IGNORECASE,
)


def strip_numeric_claims(text: str) -> str:
    """Drop sentences that assert an unverified figure, keep the rest."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    kept = [s for s in sentences if not NUMERIC_CLAIM.search(s)]
    return " ".join(kept)


def _fit_kind(scene: Scene, allowed: set[str]) -> str | None:
    """Map a disallowed scene kind to the best kind this category does use."""
    if scene.kind in allowed:
        return None
    previous = scene.kind
    if "diagram" in allowed and scene.diagram and len(scene.diagram.nodes) >= 2:
        scene.kind = "diagram"
    elif "bullets" in allowed:
        scene.kind = "bullets"
    else:
        scene.kind = next(iter(allowed), "bullets")
    return previous


def normalise_plan(plan: Plan, *, fmt: str, target_seconds: int, use_stock: bool,
                   max_stock: int = 2, strict_numbers: bool = False,
                   allowed_kinds: tuple[str, ...] | None = None) -> Plan:
    """Validate every scene and downgrade anything that would be dishonest."""
    plan.format = fmt  # type: ignore[assignment]
    plan.target_seconds = target_seconds
    notes = list(plan.notes)
    scenes: list[Scene] = []
    stock_used = 0
    allowed = set(allowed_kinds) if allowed_kinds else None

    for index, scene in enumerate(plan.scenes):
        scene.id = index + 1
        if not scene.narration:
            notes.append(f"dropped scene {scene.id}: empty narration")
            continue

        if allowed is not None:
            replaced = _fit_kind(scene, allowed)
            if replaced:
                notes.append(f"scene {scene.id}: {replaced} not used by this category -> {scene.kind}")

        if scene.kind == "terminal":
            if not (scene.demo and scene.demo.commands):
                notes.append(f"scene {scene.id}: terminal without executable demo -> code/bullets")
                scene.kind = "code" if scene.code and scene.code.content else "bullets"
            elif scene.terminal is None:
                scene.terminal = TerminalBlock(command=scene.demo.commands[-1])
            else:
                scene.terminal.lines = []  # real output is captured at render time

        if scene.kind == "api":
            if not (scene.demo and scene.demo.http):
                notes.append(f"scene {scene.id}: api without real request -> diagram/bullets")
                scene.kind = "diagram" if scene.diagram and len(scene.diagram.nodes) >= 2 else "bullets"

        if scene.kind == "code" and not (scene.code and scene.code.content.strip()):
            notes.append(f"scene {scene.id}: code scene without code -> bullets")
            scene.kind = "bullets"

        if scene.kind == "diagram":
            nodes = scene.diagram.nodes if scene.diagram else []
            if len(nodes) < 2:
                notes.append(f"scene {scene.id}: diagram with <2 nodes -> bullets")
                scene.kind = "bullets"
            elif len(nodes) > 8:
                scene.diagram.nodes = nodes[:8]  # type: ignore[union-attr]
                ids = {n.id for n in scene.diagram.nodes}  # type: ignore[union-attr]
                scene.diagram.edges = [e for e in scene.diagram.edges if e.source in ids and e.target in ids]  # type: ignore[union-attr]

        if scene.kind == "browser":
            if not (scene.browser and scene.browser.blocks):
                notes.append(f"scene {scene.id}: browser without content -> bullets")
                scene.kind = "bullets"

        if scene.kind == "stat" and len(scene.stats) < 1:
            notes.append(f"scene {scene.id}: stat without values -> bullets")
            scene.kind = "bullets"

        if strict_numbers and scene.kind == "stat" and not (scene.demo and scene.demo.commands):
            notes.append(
                f"scene {scene.id}: measurement without an executable demo -> bullets, "
                "figures removed"
            )
            scene.kind = "bullets"
            scene.stats = []
            scene.narration = strip_numeric_claims(scene.narration)
            if not scene.narration:
                notes.append(f"dropped scene {scene.id}: only unverified figures")
                continue

        if scene.kind == "stock":
            if stock_used >= max_stock:
                notes.append(f"scene {scene.id}: over the {max_stock} stock scene limit -> bullets")
                scene.kind = "bullets"
            elif not use_stock:
                notes.append(f"scene {scene.id}: stock disabled -> bullets")
                scene.kind = "bullets"
            elif not (scene.stock and scene.stock.query):
                notes.append(f"scene {scene.id}: stock without query -> bullets")
                scene.kind = "bullets"
            else:
                stock_used += 1

        if allowed is not None:
            replaced = _fit_kind(scene, allowed)
            if replaced:
                notes.append(f"scene {scene.id}: {replaced} not used by this category -> {scene.kind}")

        if scene.kind == "bullets" and len(scene.bullets) < 2:
            scene.bullets = _bullets_from_narration(scene)

        # A scene must never be a wall of text: trim runaway narration.
        words = scene.narration.split()
        if len(words) > 110:
            scene.narration = " ".join(words[:110]).rstrip(",;:") + "."
            notes.append(f"scene {scene.id}: narration truncated to 110 words")

        scenes.append(scene)

    if len(scenes) == 1:
        scenes.append(
            Scene(
                kind="outro",
                narration="That is the core idea. Apply it on your next project.",
                heading="Recap",
                bullets=_bullets_from_narration(scenes[0]),
            )
        )

    for index, scene in enumerate(scenes):
        scene.id = index + 1
    plan.scenes = scenes
    plan.notes = notes
    return plan


def plan_from_dict(data: dict[str, Any], **kwargs: Any) -> Plan:
    plan = Plan.model_validate(data)
    return normalise_plan(plan, **kwargs)
