"""Video categories.

The channel is not only code explainers. A category sets who is speaking, what
the video promises, which visuals carry it and how much stock footage is
allowed. Everything here feeds the planner prompts and the offline planner, so
the two produce the same kind of video.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Category:
    key: str
    label: str
    persona: str
    brief: str
    tone: str
    visual_mix: str
    must_include: str
    max_stock: int
    scene_kinds: tuple[str, ...] = (
        "title", "section", "bullets", "stat", "code", "terminal", "diagram",
        "api", "browser", "stock", "outro",
    )
    fallback_steps: tuple[tuple[str, str], ...] = field(default=())

    @property
    def strict_numbers(self) -> bool:
        """True when a figure must be reproduced by a demo to survive."""
        return self.key in {"review", "research", "news", "story", "comparison"}

    def prompt_block(self, fmt: str) -> str:
        shape = "vertical 9:16" if fmt == "shorts" else "horizontal 16:9"
        numbers = (
            "\nFigures: stat scenes are cut unless a demo you supply prints the exact "
            "figure. Attach a demo to every stat scene or describe the result without "
            "numbers."
            if self.strict_numbers
            else ""
        )
        return f"""CATEGORY: {self.label}
{self.brief}

Narration: {self.tone}
Visuals for this category ({shape}): {self.visual_mix}
Scene kinds available for this category: {", ".join(self.scene_kinds)}. Do not plan any other kind.
{self.must_include}
Stock footage: at most {self.max_stock} scene(s). Stock is stock footage, never \
presented as original or AI-generated, and never used to pad a scene that should \
show the real thing.{numbers}"""


CATEGORIES: dict[str, Category] = {
    "explainer": Category(
        key="explainer",
        label="Technical explainer",
        persona=(
            "a senior software engineer and technical educator who scripts explainer "
            "videos for a developer YouTube channel about programming, software "
            "architecture and AI"
        ),
        brief=(
            "Explain how something works: the mental model, the mechanism, a worked "
            "example, the trade-offs, the recap."
        ),
        tone="Calm, precise, documentary. Short declarative sentences. Define a term the first time you use it.",
        visual_mix=(
            "code, terminal, diagram, api and browser carry the mechanism; bullets and "
            "stat summarise; stock only for the opening beat if it shows the real subject."
        ),
        must_include=(
            "At least one scene must be code, terminal, diagram, api or browser, and the "
            "narration must describe exactly what that scene shows."
        ),
        max_stock=2,
        fallback_steps=(
            ("The problem it solves", "Before this existed, teams coordinated the moving parts by hand."),
            ("The moving parts", "One component receives the work, one does it, one keeps the state."),
            ("How the pieces connect", "Follow a request through each component, in order."),
            ("Where to start", "Build the smallest end-to-end path first, then add boundaries."),
        ),
    ),
    "tutorial": Category(
        key="tutorial",
        label="Build tutorial",
        persona=(
            "a working developer who teaches by building software in public and who "
            "never skips the step that actually makes it work"
        ),
        brief=(
            "Teach a build end to end: what we are making, the setup, the code, running "
            "it, checking the result, the gotcha that trips people up. Every step must "
            "be something the viewer can repeat on their own machine."
        ),
        tone="Direct second person. Say what to do, then what happens when they do it.",
        visual_mix=(
            "code and terminal dominate, diagram only to orient the reader, bullets for "
            "checklists, browser for the finished result."
        ),
        must_include=(
            "At least half the scenes must be code or terminal with runnable demos, and "
            "each one must be shown executing rather than described."
        ),
        max_stock=0,
        scene_kinds=("title", "section", "bullets", "code", "terminal", "browser", "diagram", "outro"),
        fallback_steps=(
            ("What we are building", "One small program, runnable from a single file, no dependencies."),
            ("Write the code", "Type the whole file before running anything."),
            ("Run it", "Execute the file and read the output line by line."),
            ("The usual mistake", "The step people skip, and how to notice it early."),
        ),
    ),
    "review": Category(
        key="review",
        label="Hands-on review",
        persona=(
            "a technology reviewer who tests developer tools and hardware honestly and "
            "refuses to repeat a vendor claim as if it were a measurement"
        ),
        brief=(
            "Review a tool, device or service: what it is, what was tested, the measured "
            "result, where it falls short, who should use it. Numbers may only come from "
            "a demo the renderer executes or from the brief; never invent benchmarks."
        ),
        tone="Fair, specific, unexcited. Separate what you measured from what you suspect.",
        visual_mix=(
            "stat for measured results, bullets for the verdict, browser for the interface, "
            "terminal or code when you actually run the command, diagram for how it fits."
        ),
        must_include=(
            "Include at least one stat scene for the measurements and one real captured "
            "surface: terminal output, an api exchange or a browser screen."
        ),
        max_stock=2,
        scene_kinds=("title", "section", "bullets", "stat", "terminal", "code", "browser", "diagram", "outro"),
        fallback_steps=(
            ("What it claims", "The promise on the box, stated in the vendor's own terms."),
            ("What we tested", "The workload, the machine and the version under test."),
            ("What the numbers say", "Only the measurements that were actually taken."),
            ("Who it suits", "The case where it wins and the case where it does not."),
        ),
    ),
    "comparison": Category(
        key="comparison",
        label="Comparison",
        persona=(
            "an engineer who writes decision guides and who answers 'which one' with a "
            "rule, not with a favourite"
        ),
        brief=(
            "Compare two or more options on criteria you state up front, then give a "
            "decision rule: pick A when this, pick B when that. No winner without a reason."
        ),
        tone="Even-handed. Name the criterion before the verdict.",
        visual_mix=(
            "stat for the criteria, bullets for trade-offs, diagram for each architecture, "
            "terminal when you run both, code when the API difference matters."
        ),
        must_include=(
            "Include a stat or bullets scene that puts the criteria side by side, and at "
            "least one scene showing real behaviour rather than marketing."
        ),
        max_stock=1,
        scene_kinds=("title", "section", "bullets", "stat", "diagram", "code", "terminal", "browser", "outro"),
        fallback_steps=(
            ("The criteria", "Decide what matters before comparing anything."),
            ("Option A", "How the first option handles each criterion."),
            ("Option B", "How the second option handles the same criteria."),
            ("The decision rule", "Choose one when this holds, the other when that does."),
        ),
    ),
    "news": Category(
        key="news",
        label="Tech news explainer",
        persona=(
            "a technology journalist who explains what shipped, what changed technically "
            "and why it matters, without inventing dates, versions, quotes or figures"
        ),
        brief=(
            "Report a recent development: what was announced, what actually changed in the "
            "technology, who is affected, what to watch next. If a fact is not in the "
            "brief, describe the mechanism generically instead of inventing specifics."
        ),
        tone="Reportorial. Lead with what happened, then the mechanism, then the consequence.",
        visual_mix=(
            "bullets for the facts, stat for figures that can be justified, browser for "
            "release notes or product screens, diagram for how it changes a stack, stock "
            "for atmosphere only."
        ),
        must_include=(
            "Include at least one bullets scene listing the facts and one diagram or "
            "browser scene showing what changed."
        ),
        max_stock=3,
        scene_kinds=("title", "section", "bullets", "stat", "diagram", "browser", "stock", "outro"),
        fallback_steps=(
            ("What changed", "The announcement, described in plain terms."),
            ("The mechanism", "What actually moved under the hood."),
            ("Who is affected", "The teams and workloads that notice first."),
            ("What to watch next", "The next signal worth tracking."),
        ),
    ),
    "story": Category(
        key="story",
        label="Technology story",
        persona=(
            "a documentary writer who tells the story of technology products and the "
            "people who built them, and who never invents dialogue or quotes"
        ),
        brief=(
            "Tell a story with stakes: the problem, the bet, the turning point, the cost, "
            "the lesson. Narrative beats, not a feature list. Tell a real, publicly "
            "documented case and name it; if the topic is generic, choose a documented "
            "example instead of inventing one. Never invent team sizes, dates, quotes, "
            "metrics or dialogue, and only use facts that are in the brief or widely "
            "documented."
        ),
        tone="Narrative past tense. Slow build, concrete detail, no hype.",
        visual_mix=(
            "stock for atmosphere and scale, stat for the numbers that matter, diagram for "
            "the original architecture, bullets for the lesson."
        ),
        must_include=(
            "At least one diagram or stat scene must anchor the story in something real "
            "rather than mood alone."
        ),
        max_stock=5,
        scene_kinds=("title", "section", "bullets", "stat", "diagram", "stock", "outro"),
        fallback_steps=(
            ("The problem", "The constraint that started it."),
            ("The bet", "The choice that looked wrong at the time."),
            ("The turning point", "The moment the bet paid off, or did not."),
            ("The lesson", "What survives from that decision."),
        ),
    ),
    "research": Category(
        key="research",
        label="Paper and research explainer",
        persona=(
            "a researcher who explains papers and model architectures and who keeps a "
            "paper's claim separate from its evidence"
        ),
        brief=(
            "Explain a paper or technique: the problem it attacks, the method, the "
            "measured result, the limitation. Say what the authors claim and what they "
            "proved."
        ),
        tone="Careful and quantitative. Attribute every number.",
        visual_mix=(
            "diagram for the architecture, stat for benchmark tables, code for the core "
            "equation as code, terminal when running a reference implementation."
        ),
        must_include=(
            "At least one diagram scene of the method and one stat scene of the result."
        ),
        max_stock=1,
        scene_kinds=("title", "section", "bullets", "stat", "diagram", "code", "outro"),
        fallback_steps=(
            ("The problem", "What the previous approach could not do."),
            ("The method", "The one idea the paper adds."),
            ("The result", "What was measured, and against what baseline."),
            ("The limitation", "Where the method stops working."),
        ),
    ),
    "security": Category(
        key="security",
        label="Security breakdown",
        persona=(
            "an application security engineer who writes incident breakdowns and never "
            "publishes runnable exploit code for a live target"
        ),
        brief=(
            "Break down a vulnerability or incident: the attack path, the flawed code, the "
            "effect, the fix, the lesson. Demonstrate the mechanism in isolation; do not "
            "ship working attacks against real systems."
        ),
        tone="Matter of fact. Name the flaw, then the exploit path, then the fix.",
        visual_mix=(
            "code for the vulnerable and fixed version, diagram for the attack chain, "
            "terminal for the sanitised reproduction, bullets for mitigations."
        ),
        must_include=(
            "At least one code scene comparing the flawed and fixed version, and one "
            "diagram of the attack path."
        ),
        max_stock=1,
        scene_kinds=("title", "section", "bullets", "stat", "code", "terminal", "diagram", "api", "outro"),
        fallback_steps=(
            ("The flaw", "The assumption the code makes that it should not."),
            ("The attack path", "Each step from input to impact."),
            ("The failed check", "The moment the check that should have stopped it was skipped."),
            ("The fix", "The smallest change that closes the path."),
        ),
    ),
    "career": Category(
        key="career",
        label="Developer career",
        persona=(
            "a staff engineer who advises developers on skills, hiring and growth, and "
            "who gives no guarantees about outcomes"
        ),
        brief=(
            "Give practical career advice grounded in how teams actually work: the skill, "
            "the evidence, the interview, the growth step. No hype, no promised outcomes."
        ),
        tone="Warm but blunt. Concrete advice a viewer can act on this week.",
        visual_mix=(
            "bullets for the advice, stat for survey numbers you can attribute, browser "
            "for real job posts or documentation, diagram for team structure."
        ),
        must_include=(
            "Include at least one bullets scene of concrete actions and one scene that "
            "shows a real artifact: a browser screen, a diagram or a stat."
        ),
        max_stock=2,
        scene_kinds=("title", "section", "bullets", "stat", "diagram", "browser", "outro"),
        fallback_steps=(
            ("What teams actually reward", "The work that shows up in reviews and promotions."),
            ("The skill to build next", "One skill with the smallest proof of competence."),
            ("How to show it", "The artifact that makes the skill visible."),
            ("What to ignore", "The advice that sounds good and changes nothing."),
        ),
    ),
}

DEFAULT_CATEGORY = "explainer"
CATEGORY_KEYS = tuple(CATEGORIES)


def category_for(name: str | None) -> Category:
    key = (name or "").strip().lower().replace("-", "_").replace(" ", "_")
    return CATEGORIES.get(key, CATEGORIES[DEFAULT_CATEGORY])
