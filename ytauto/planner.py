"""Turn a topic or a pasted script into a validated scene plan.

The planner is deliberately strict about honesty: terminal output and HTTP
responses are never written by the model. Instead the model describes an
executable demo project, and the pipeline runs it to capture real output.
"""

from __future__ import annotations

import math
import re
from typing import Any

from pydantic import ValidationError

from .categories import Category, category_for
from .config import VideoSpec
from .llm import LLMClient, LLMUnavailable, extract_json
from .logging_utils import get_logger
from .scene import Plan, Scene, normalise_plan, strip_markup

log = get_logger("ytauto.planner")

WORDS_PER_SECOND = 2.55

SYSTEM_PROMPT = """You are {persona}.

You output only valid JSON. No prose, no markdown fences.

The videos are visual: every scene has a picture, and the narration has to match \
it. Describe exactly what is on screen at that moment, using the same names the \
viewer sees. Never say "as you can see" without naming the thing.

Absolute rules:
- Never invent command output, HTTP responses, benchmark numbers, dates, versions, \
quotes or people. If a scene needs real output, describe a runnable demo project and \
let the renderer execute it.
- Demo projects must run offline with python3 standard library only. No pip \
install, no network calls, no Docker, no external services.
- No markdown, no emojis, no URLs, no hashtags in narration.
- Do not claim the footage is AI-generated. Stock footage is stock footage.
- Accuracy beats decoration. If unsure about a detail, explain the concept \
precisely without inventing specifics."""


def system_prompt(category: Category) -> str:
    return SYSTEM_PROMPT.format(persona=category.persona)


def _stock_rule(category: Category) -> str:
    if category.max_stock <= 0:
        return (
            "not allowed in this category: every scene must show real work, "
            "a diagram or a screen"
        )
    return (
        "only when real footage genuinely helps (opening, data centre, abstract "
        f"scale). Max {category.max_stock} per video."
    )


def _scene_spec_text(fmt: str, category: Category) -> str:
    max_chars = 40 if fmt == "shorts" else 58
    max_lines = 16 if fmt == "shorts" else 22
    stock_rule = _stock_rule(category)
    return f"""Scene object:
{{
  "kind": "title|section|bullets|stat|code|terminal|diagram|api|browser|stock|outro",
  "heading": "short on-screen title, <= 60 chars",
  "narration": "1-3 spoken sentences, 15-45 words, describes what is on screen",
  "caption": "optional one-line takeaway <= 90 chars",
  "bullets": ["3-4 short items, <= 70 chars each"],
  "stats": [{{"value": "1.8s", "label": "what it measures", "note": "optional context"}}],
  "code": {{"language": "python", "filename": "main.py", "content": "complete snippet", "highlight_lines": [4]}},
  "demo": {{
    "files": [{{"path": "main.py", "content": "complete runnable file"}}],
    "commands": ["python3 main.py"],
    "server": {{"command": "python3 server.py", "port": 8000, "ready_path": "/health"}},
    "http": {{"method": "GET", "path": "/health", "headers": {{}}, "body": null}}
  }},
  "diagram": {{
    "direction": "lr|tb",
    "nodes": [{{"id": "a", "label": "API", "kind": "service|client|db|queue|cache|cloud|api|file|user|gateway", "note": "optional"}}],
    "edges": [{{"source": "a", "target": "b", "label": "HTTPS"}}]
  }},
  "browser": {{"url": "https://example.dev", "blocks": [{{"type": "heading|text|list|code|table|badge|input", "text": "...", "items": [], "rows": [[]], "language": "json"}}]}},
  "stock": {{"query": "specific footage search terms"}}
}}

How each scene is drawn:
- Every scene animates in: headings pop in word by word, panels slide up, numbers \
count up. Write narration that matches that reveal, not a static description.
- The visual has to be specific to this sentence. "Authentic delivery" guidance: \
replace "a diagram of the system" with "a three box diagram: client, gateway, queue".
- Never describe footage that the renderer cannot show. Only use the kinds below.

Kind rules:
- code: complete, syntactically correct snippet. Max {max_lines} lines, max {max_chars} characters per line. Use "highlight_lines" to point at the key line.
- terminal: MUST include "demo" with files + commands. Do NOT write terminal output.
- api: MUST include "demo" with files + server + http. Do NOT write response_status or response_body.
- diagram: 3-7 nodes, edges reference node ids.
- browser: 3-6 blocks, plausible UI text for a developer tool.
- stock: {stock_rule}
- bullets: 3-4 concrete items, not generic filler.
- stat: only with numbers you can justify. Attach a "demo" whose program prints the exact figure; the renderer deletes any figure it cannot find in the captured output. Put the reasoning in "note" or skip the scene."""


OUTLINE_PROMPT = """Create the outline for a {minutes:.0f}-minute video about:

TOPIC: {topic}

{category}

Return JSON:
{{
  "title": "specific, curiosity-driven title <= 60 chars",
  "subtitle": "one-line promise <= 90 chars",
  "sections": [{{"heading": "section title", "goal": "what the viewer learns"}}]
}}

Requirements:
- Exactly {count} sections.
- Build a real arc: hook, the substance in the beats this category expects, one concrete example, the counterpoint, a recap.
- Every section has to be visualisable with the kinds listed above, not with talking-head filler.
- No fluff sections like "Introduction" or "Conclusion". Title the sections by their idea."""


def _section_prompt(section: dict[str, str], index: int, count: int, budget: int,
                    fmt: str, topic: str, category: Category, words: int = 0) -> str:
    shape = "vertical 9:16" if fmt == "shorts" else "horizontal 16:9"
    category_block = category.prompt_block(fmt)
    must_include = category.must_include
    length_line = (
        f"- The whole section carries about {words} spoken words "
        f"({words / 2.5:.0f} seconds). Split that across the {budget} scenes."
        if words
        else ""
    )
    return f"""Write {budget} scenes for section {index + 1}/{count} of a {shape} video \
about: {topic}

{category_block}

SECTION: {section.get('heading', '')}
GOAL: {section.get('goal', '')}

Return JSON: {{"scenes": [ ...scene objects... ]}}

Requirements:
- {budget} scenes, each 15-45 words of narration (about 7-12 seconds).
{length_line}
- {must_include}
- The narration of each scene must describe precisely what that scene shows: name \
the function, the variable, the arrow or the panel the viewer is looking at, in the \
order the eye hits them. Describe the visual, then say what it means.
- Vary the visual kind from scene to scene. Two code scenes in a row must show \
different files or different parts of the file.
- Do not repeat the previous section's material. No intro/outro phrasing inside \
the section.
{_scene_spec_text(fmt, category)}"""


SHORT_PROMPT = """Write a {seconds}-second YouTube Shorts script for a creator channel.

TOPIC: {topic}

{category}

Return JSON:
{{
  "title": "<= 50 chars",
  "subtitle": "one-line promise",
  "scenes": [ ...scene objects... ]
}}

Requirements:
- Exactly {count} scenes, 12-30 words of narration each (4-7 seconds).
- Scene 1 is kind "title", the last scene is kind "outro" with 3 recap bullets.
- {must_include}
- One idea only, no listicle fluff. The last narration line should land the takeaway.
{scene_spec}"""


SCRIPT_PROMPT = """A creator wrote this narration for a video. \
Do not rewrite the narration. Assign a visual to each beat.

{category}

NARRATION BEATS (keep each narration exactly as written, word for word):
{beats}

FORMAT: {fmt}

Return JSON: {{"scenes": [ ...scene objects... ]}} with exactly {count} scenes, one per beat, in order.

Requirements:
- narration = the beat text, unchanged.
- Pick the visual that the beat describes: kind code/terminal/diagram/api/browser \
when the beat explains code, execution, architecture or an API; bullets/stat when \
it lists ideas or numbers; browser for a real screen or document; stock only if the \
beat is purely atmospheric and the category allows it.
- heading: <= 60 chars summarising the beat.
- For terminal/api scenes include a complete runnable "demo" (python3 stdlib only).
  Never write expected output.
{scene_spec}"""


def scenes_from(data: dict) -> list[Scene]:
    """Keep the scene objects a model returned and ignore stray entries.

    Models sometimes append a bare string such as "stock" to the scenes list.
    One bad element must not throw away an otherwise usable plan.
    """
    scenes: list[Scene] = []
    for item in data.get("scenes") or []:
        if not isinstance(item, dict):
            log.warning("ignoring non-object scene entry: %r", item)
            continue
        try:
            scenes.append(Scene.model_validate(item))
        except ValidationError as exc:
            log.warning("ignoring invalid scene: %s", exc)
    return scenes


class Planner:
    def __init__(self, client: LLMClient, spec: VideoSpec):
        self.client = client
        self.spec = spec
        self.fmt = spec.fmt
        self.category = category_for(spec.category)
        self.system = system_prompt(self.category)
        self._shown_code: set[str] = set()
        self._shown_terminal: set[str] = set()

    # ------------------------------------------------------------------ entry
    def build(self) -> Plan:
        if self.spec.script:
            return self._plan_script()
        return self._plan_topic()

    # ------------------------------------------------------------------ topic
    def _plan_topic(self) -> Plan:
        if not self.client.configured:
            raise LLMUnavailable("no LLM provider configured")
        if self.spec.fmt == "shorts" or self.spec.target_seconds <= 100:
            return self._plan_short()
        return self._plan_long()

    def _plan_short(self) -> Plan:
        count = max(5, min(10, round(self.spec.target_seconds / 6.2)))
        prompt = SHORT_PROMPT.format(
            seconds=self.spec.target_seconds,
            topic=self.spec.topic,
            count=count,
            category=self.category.prompt_block("shorts"),
            must_include=self.category.must_include,
            scene_spec=_scene_spec_text("shorts", self.category),
        )
        data = extract_json(
            self.client.complete(self.system, prompt, max_tokens=4000, temperature=0.7)
        )
        plan = Plan(
            title=str(data.get("title") or self.spec.topic)[:90],
            subtitle=data.get("subtitle"),
            source="topic",
            scenes=scenes_from(data),
        )
        return normalise_plan(
            plan, fmt=self.fmt, target_seconds=self.spec.target_seconds,
            use_stock=self.spec.use_stock_footage, max_stock=self.category.max_stock,
            strict_numbers=self.category.strict_numbers,
            allowed_kinds=self.category.scene_kinds,
        )

    def _plan_long(self) -> Plan:
        section_count = max(4, min(9, round(self.spec.target_seconds / 75)))
        outline_prompt = OUTLINE_PROMPT.format(
            minutes=self.spec.target_seconds / 60,
            topic=self.spec.topic,
            count=section_count,
            category=self.category.prompt_block(self.fmt),
        )
        outline = extract_json(
            self.client.complete(self.system, outline_prompt, max_tokens=1600, temperature=0.6)
        )
        sections = [s for s in outline.get("sections", []) if s.get("heading")][:section_count]
        if not sections:
            raise LLMUnavailable("outline contained no sections")

        target_scenes = max(6, round(self.spec.target_seconds / 9.0))
        per_section = max(2, round(target_scenes / len(sections)))
        words_per_section = max(60, int(self.spec.target_seconds * 2.5 / len(sections)))
        scenes: list[Scene] = []
        for index, section in enumerate(sections):
            budget = per_section
            if index == 0:
                budget += 1  # room for the title scene
            try:
                prompt = _section_prompt(
                    section, index, len(sections), budget, self.fmt, self.spec.topic,
                    self.category, words=words_per_section,
                )
                data = extract_json(
                    self.client.complete(self.system, prompt, max_tokens=4200, temperature=0.65)
                )
                new_scenes = scenes_from(data)
                if new_scenes:
                    scenes.extend(new_scenes)
            except Exception as exc:  # noqa: BLE001 - keep the rest of the video
                log.warning("section %d failed: %s", index + 1, exc)
                continue

        if len(scenes) < 3:
            raise LLMUnavailable("planner produced too few scenes")

        if scenes[0].kind != "title":
            scenes.insert(
                0,
                Scene(
                    kind="title",
                    heading=outline.get("title") or self.spec.topic,
                    narration=self.spec.topic + ". Here is how it actually works.",
                    caption=outline.get("subtitle"),
                ),
            )
        if scenes[-1].kind != "outro":
            scenes.append(
                Scene(
                    kind="outro",
                    heading="Recap",
                    narration="That is the core of it. Build something small with it today.",
                    bullets=[s.heading for s in scenes if s.heading][-3:],
                )
            )

        plan = Plan(
            title=str(outline.get("title") or self.spec.topic)[:90],
            subtitle=outline.get("subtitle"),
            source="topic",
            scenes=scenes,
        )
        return normalise_plan(
            plan, fmt=self.fmt, target_seconds=self.spec.target_seconds,
            use_stock=self.spec.use_stock_footage, max_stock=self.category.max_stock,
            strict_numbers=self.category.strict_numbers,
            allowed_kinds=self.category.scene_kinds,
        )

    # ----------------------------------------------------------------- script
    def _plan_script(self) -> Plan:
        beats = split_script(self.spec.script, fmt=self.fmt)
        if not beats:
            raise LLMUnavailable("script contained no usable sentences")
        scenes: list[Scene] = []
        fell_back = False
        batch_size = 5 if self.fmt == "shorts" else 4
        for start in range(0, len(beats), batch_size):
            batch = beats[start : start + batch_size]
            prompt = SCRIPT_PROMPT.format(
                beats="\n".join(f"{i + 1}. {beat}" for i, beat in enumerate(batch)),
                fmt=self.fmt,
                count=len(batch),
                category=self.category.prompt_block(self.fmt),
                scene_spec=_scene_spec_text(self.fmt, self.category),
            )
            try:
                data = extract_json(
                    self.client.complete(self.system, prompt, max_tokens=3800, temperature=0.4)
                )
                produced = [Scene.model_validate(item) for item in data.get("scenes", [])]
            except Exception as exc:  # noqa: BLE001
                log.warning("script batch %d failed: %s", start // batch_size + 1, exc)
                produced = []
            if len(produced) != len(batch):
                fell_back = True
                produced = [self._script_fallback_scene(beat, start + i) for i, beat in enumerate(batch)]
            else:
                for beat, scene in zip(batch, produced):
                    scene.narration = beat  # never let the model rewrite the script
            scenes.extend(produced)

        title = derive_title(self.spec.script, self.spec.topic)
        plan = Plan(title=title, source="script", scenes=scenes)
        if fell_back:
            plan.notes.append("Some scenes used the built-in layout because the LLM was unavailable.")
        return normalise_plan(
            plan, fmt=self.fmt, target_seconds=self.spec.target_seconds,
            use_stock=self.spec.use_stock_footage, max_stock=self.category.max_stock,
            strict_numbers=self.category.strict_numbers,
            allowed_kinds=self.category.scene_kinds,
        )

    def _script_fallback_scene(self, beat: str, index: int) -> Scene:
        from .fallback_planner import scene_for_beat

        return scene_for_beat(beat, index, self._shown_code, self._shown_terminal)


def _key_phrases(text: str, limit: int = 4) -> list[str]:
    words = re.findall(r"[A-Za-z0-9_\-\.]+", strip_markup(text))
    stop = {
        "the", "and", "for", "with", "that", "this", "from", "into", "your", "you",
        "are", "was", "were", "will", "can", "have", "has", "its", "they", "them",
        "then", "than", "when", "what", "which", "how", "not", "but", "all", "any",
        "use", "using", "used", "one", "two", "each", "more", "most", "some", "just",
    }
    phrases: list[str] = []
    current: list[str] = []
    for word in words:
        if word.lower() in stop or len(word) < 3:
            if len(current) >= 2:
                phrases.append(" ".join(current[:4]).capitalize())
            current = []
            continue
        current.append(word)
        if len(current) >= 3:
            phrases.append(" ".join(current).capitalize())
            current = []
    if len(current) >= 2:
        phrases.append(" ".join(current[:4]).capitalize())
    seen: set[str] = set()
    unique = []
    for phrase in phrases:
        key = phrase.lower()
        if key in seen:
            continue
        seen.add(key)
        unique.append(phrase)
    return unique[:limit] or [strip_markup(text)[:60]]


def split_script(script: str, fmt: str = "long") -> list[str]:
    """Split a pasted script into narration beats at sentence boundaries."""
    text = strip_markup(script.replace("\n", " "))
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    if not sentences:
        return []
    target_words = 22 if fmt == "shorts" else 38
    max_sentences = 2 if fmt == "shorts" else 3
    beats: list[str] = []
    current: list[str] = []
    count = 0
    for sentence in sentences:
        words = len(sentence.split())
        if current and (count + words > target_words * 1.5 or len(current) >= max_sentences):
            beats.append(" ".join(current))
            current = []
            count = 0
        current.append(sentence)
        count += words
        if count >= target_words:
            beats.append(" ".join(current))
            current = []
            count = 0
    if current:
        beats.append(" ".join(current))
    return [b for b in beats if len(b.split()) >= 3]


def derive_title(script: str, topic: str) -> str:
    if topic:
        return topic[:90]
    first = split_script(script)
    if first:
        words = first[0].split()
        return " ".join(words[:9]).rstrip(".,:;")[:90]
    return "Technical explainer"


def estimate_duration(scenes: list[Scene], speed: float = 1.05) -> float:
    words = sum(scene.word_count for scene in scenes)
    return words / (WORDS_PER_SECOND * max(0.7, speed))


MIN_SCENE_WORDS = 12


def _trim_to_words(text: str, allowed: int) -> str:
    """Shorten narration to about `allowed` words, on a sentence boundary."""
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
    if not sentences:
        return text
    kept: list[str] = []
    words = 0
    for sentence in sentences:
        count = len(sentence.split())
        if kept and words + count > allowed * 1.15:
            break
        kept.append(sentence)
        words += count
        if words >= allowed:
            break
    return " ".join(kept)


def fit_duration(plan: Plan, target_seconds: int, speed: float = 1.0,
                 min_scenes: int = 5) -> Plan:
    """Trim narration until the spoken length lands near the requested duration.

    The planner overshoots its word budget often enough that a 45s short came
    back at 90s. Trimming keeps every beat (and the ending) instead of dropping
    scenes, unless the plan has more scenes than the budget can fill.
    """
    budget = int(target_seconds * WORDS_PER_SECOND * max(0.7, speed))
    if plan.total_words <= budget * 1.05:
        return plan

    scenes = list(plan.scenes)
    keep = max(min_scenes, budget // MIN_SCENE_WORDS)
    if len(scenes) > keep:
        outro = scenes[-1] if scenes[-1].kind == "outro" else None
        head = scenes[: keep - (1 if outro else 0)]
        scenes = head + ([outro] if outro else [])
        log.info("trimmed %d scenes to fit %ds", len(plan.scenes) - len(scenes), target_seconds)

    total = sum(scene.word_count for scene in scenes) or 1
    remaining = budget
    for index, scene in enumerate(scenes):
        share = max(MIN_SCENE_WORDS, round(budget * scene.word_count / total))
        if index == len(scenes) - 1:
            share = max(MIN_SCENE_WORDS, remaining)
        scene.narration = _trim_to_words(scene.narration, share)
        remaining = max(MIN_SCENE_WORDS, remaining - scene.word_count)

    while len(scenes) > min_scenes and sum(s.word_count for s in scenes) > budget * 1.15:
        del scenes[-2 if scenes[-1].kind == "outro" else -1]
    plan.scenes = scenes
    log.info("fitted narration to %d words (~%.0fs) for a %ds target",
             plan.total_words, estimate_duration(scenes, speed), target_seconds)
    return plan


def scene_budget(target_seconds: int, fmt: str) -> int:
    per_scene = 6.5 if fmt == "shorts" else 9.0
    return max(4, min(120, math.ceil(target_seconds / per_scene)))
