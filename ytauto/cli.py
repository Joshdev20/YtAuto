"""Command line entry point."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from .categories import CATEGORY_KEYS
from .config import RuntimePaths, spec_from_env
from .logging_utils import get_logger, set_logging
from .pipeline import Pipeline


def check_environment() -> None:
    missing = [tool for tool in ("ffmpeg", "ffprobe") if shutil.which(tool) is None]
    if missing:
        raise SystemError(
            f"missing required tools: {', '.join(missing)}. Install ffmpeg first."
        )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate a technical explainer video.")
    parser.add_argument("--topic", help="video topic")
    parser.add_argument("--script", help="full narration script")
    parser.add_argument("--script-file", help="read the script from a file")
    parser.add_argument("--format", choices=["shorts", "long"])
    parser.add_argument("--category", choices=list(CATEGORY_KEYS), help="video category")
    parser.add_argument("--seconds", type=int)
    parser.add_argument("--quality", choices=["1080p", "720p"])
    parser.add_argument("--voice")
    parser.add_argument("--speed", type=float)
    parser.add_argument("--no-music", action="store_true", default=None)
    parser.add_argument("--no-stock", action="store_true", default=None)
    parser.add_argument("--skip-llm", action="store_true", default=None)
    parser.add_argument("--out")
    parser.add_argument("--json", action="store_true", help="print a JSON result line")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    # Flags override the environment only when the caller actually passed them,
    # so a GitHub Actions job can configure everything through env alone.
    for key, value in (
        ("VIDEO_TOPIC", args.topic),
        ("VIDEO_SCRIPT", args.script),
        ("VIDEO_FORMAT", args.format),
        ("VIDEO_CATEGORY", args.category),
        ("VIDEO_SECONDS", args.seconds),
        ("VIDEO_QUALITY", args.quality),
        ("VIDEO_VOICE", args.voice),
        ("SPEECH_SPEED", args.speed),
        ("OUTPUT_DIR", args.out),
    ):
        if value is not None and value != "":
            os.environ[key] = str(value)
    if args.no_music:
        os.environ["BACKGROUND_MUSIC"] = "false"
    if args.no_stock:
        os.environ["USE_STOCK_FOOTAGE"] = "false"
    if args.skip_llm:
        os.environ["SKIP_LLM"] = "true"
    if args.script_file:
        os.environ["VIDEO_SCRIPT"] = Path(args.script_file).read_text(encoding="utf-8")

    set_logging(os.environ.get("LOG_LEVEL", "INFO"))
    log = get_logger("ytauto")
    check_environment()

    spec = spec_from_env()
    if not spec.topic and not spec.script:
        log.error("provide a topic or a script")
        return 2
    if spec.script and not spec.topic:
        spec.topic = ""
    log.info(
        "format=%s %dx%d target=%ds voice=%s category=%s music=%s stock=%s",
        spec.fmt, spec.width, spec.height, spec.target_seconds,
        spec.voice, spec.category, spec.background_music, spec.use_stock_footage,
    )

    paths = RuntimePaths.create(spec.output_dir)
    pipeline = Pipeline(spec, paths)
    try:
        result = pipeline.run()
    except Exception as exc:  # noqa: BLE001
        log.exception("render failed")
        if args.json:
            print(json.dumps({"ok": False, "error": str(exc)}))
        return 1

    payload = {
        "ok": True,
        "output": str(result.output),
        "duration_seconds": round(result.duration, 2),
        "size_mb": round(result.size_mb, 2),
        "scenes": len(result.plan.scenes),
        "title": result.plan.title,
        "category": spec.category,
        "artifacts": [str(path) for path in result.artifacts],
        "notes": result.notes[:10],
    }
    if args.json:
        print(json.dumps(payload))
    output_env = os.environ.get("GITHUB_OUTPUT")
    if output_env:
        with open(output_env, "a", encoding="utf-8") as handle:
            handle.write(f"video_path={result.output}\n")
            handle.write(f"duration={result.duration:.2f}\n")
            handle.write(f"size_mb={result.size_mb:.2f}\n")
            handle.write(f"title={result.plan.title}\n")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
