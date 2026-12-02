"""Configuration and input parsing.

All user input arrives through environment variables so that GitHub Actions can
pass ``workflow_dispatch`` inputs without ever interpolating them into a shell
command.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from .categories import DEFAULT_CATEGORY, CATEGORY_KEYS

FORMATS = ("shorts", "long")

# Target durations (seconds). Shorts are capped at 60s by YouTube; long-form is
# capped at 20 minutes but we keep a sane default because every minute costs
# CPU time on the runner.
DEFAULT_SECONDS = {"shorts": 45, "long": 480}
MAX_SECONDS = {"shorts": 59, "long": 1200}

RESOLUTIONS = {
    # (width, height)
    ("shorts", "1080p"): (1080, 1920),
    ("shorts", "720p"): (720, 1280),
    ("long", "1080p"): (1920, 1080),
    ("long", "720p"): (1280, 720),
}

VOICES = (
    "am_michael",
    "am_adam",
    "am_onyx",
    "am_fenrir",
    "af_heart",
    "af_bella",
    "af_sarah",
    "af_nicole",
    "bm_george",
    "bm_fable",
    "bf_emma",
    "bf_isabella",
)


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def _env_bool(name: str, default: bool) -> bool:
    raw = _env(name).lower()
    if not raw:
        return default
    return raw in {"1", "true", "yes", "y", "on"}


def _env_int(name: str, default: int) -> int:
    raw = _env(name)
    if not raw:
        return default
    try:
        return int(float(raw))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    raw = _env(name)
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


@dataclass
class VideoSpec:
    topic: str = ""
    script: str = ""
    fmt: str = "long"
    target_seconds: int = 480
    quality: str = "1080p"
    voice: str = "am_michael"
    speech_speed: float = 0.9
    background_music: bool = True
    use_stock_footage: bool = True
    retention_days: int = 14
    seed: int = 7
    skip_llm: bool = False
    llm_provider: str = "auto"
    category: str = DEFAULT_CATEGORY
    crf: int = 21
    fps: int = 30
    max_scenes: int = 90
    allow_code_execution: bool = True

    width: int = 1920
    height: int = 1080

    # Filled in by the pipeline.
    title: str = ""
    output_dir: Path = field(default_factory=lambda: Path("out"))

    def __post_init__(self) -> None:
        if self.fmt not in FORMATS:
            self.fmt = "long"
        if self.quality not in {"1080p", "720p"}:
            self.quality = "1080p"
        if self.voice not in VOICES:
            self.voice = "am_michael"
        self.category = (self.category or "").strip().lower().replace("-", "_").replace(" ", "_")
        if self.category not in CATEGORY_KEYS:
            self.category = DEFAULT_CATEGORY
        self.speech_speed = min(max(self.speech_speed, 0.7), 1.4)
        self.target_seconds = max(20, min(self.target_seconds, MAX_SECONDS[self.fmt]))
        self.retention_days = max(1, min(self.retention_days, 90))
        self.crf = max(16, min(self.crf, 30))
        self.fps = 30 if self.fps not in (24, 25, 30) else self.fps
        self.width, self.height = RESOLUTIONS[(self.fmt, self.quality)]
        self.topic = _clean_input(self.topic)
        self.script = _clean_input(self.script)

    @property
    def is_vertical(self) -> bool:
        return self.height > self.width

    @property
    def aspect(self) -> str:
        return "9:16" if self.is_vertical else "16:9"

    @property
    def slug(self) -> str:
        base = self.title or self.topic or "video"
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", base).strip("-").lower()
        return (slug or "video")[:60]

    @property
    def output_path(self) -> Path:
        return self.output_dir / f"{self.slug}-{self.fmt}.mp4"


def _clean_input(text: str) -> str:
    """Normalise line endings and trim a pasted script's surrounding noise."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text


def spec_from_env() -> VideoSpec:
    """Build a :class:`VideoSpec` from environment variables."""
    fmt = _env("VIDEO_FORMAT", "long").lower()
    if fmt not in FORMATS:
        fmt = "long"

    default_seconds = DEFAULT_SECONDS[fmt]
    target = _env_int("VIDEO_SECONDS", 0) or default_seconds

    script = _env("VIDEO_SCRIPT")
    script_file = _env("VIDEO_SCRIPT_FILE")
    if script_file:
        path = Path(script_file)
        if path.exists():
            script = path.read_text(encoding="utf-8")

    return VideoSpec(
        topic=_env("VIDEO_TOPIC"),
        script=script,
        fmt=fmt,
        target_seconds=target,
        quality=_env("VIDEO_QUALITY", "1080p"),
        voice=_env("VIDEO_VOICE", "am_michael"),
        speech_speed=_env_float("SPEECH_SPEED", 0.9),
        background_music=_env_bool("BACKGROUND_MUSIC", True),
        use_stock_footage=_env_bool("USE_STOCK_FOOTAGE", True),
        retention_days=_env_int("ARTIFACT_RETENTION_DAYS", 14),
        seed=_env_int("VIDEO_SEED", 7),
        skip_llm=_env_bool("SKIP_LLM", False),
        llm_provider=_env("LLM_PROVIDER", "auto").lower(),
        category=_env("VIDEO_CATEGORY", DEFAULT_CATEGORY).lower(),
        crf=_env_int("VIDEO_CRF", 21),
        fps=_env_int("VIDEO_FPS", 30),
        max_scenes=_env_int("MAX_SCENES", 90),
        allow_code_execution=_env_bool("ALLOW_CODE_EXECUTION", True),
        output_dir=Path(_env("OUTPUT_DIR", "out")),
    )


@dataclass
class RuntimePaths:
    work: Path
    models: Path
    cache: Path
    fonts: Path
    out: Path

    @classmethod
    def create(cls, output_dir: Path) -> "RuntimePaths":
        root = Path(_env("YT_AUTO_WORK", ".ytauto-work"))
        paths = cls(
            work=root,
            models=Path(_env("KOKORO_MODEL_DIR", str(root / "models"))),
            cache=Path(_env("YT_AUTO_CACHE", str(root / "cache"))),
            fonts=Path(_env("FONT_DIR", str(root / "fonts"))),
            out=output_dir,
        )
        for p in (paths.work, paths.models, paths.cache, paths.fonts, paths.out):
            p.mkdir(parents=True, exist_ok=True)
        return paths
