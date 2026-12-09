"""End-to-end video pipeline."""

from __future__ import annotations

import json
import math
import os
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import video
from .audio import build_narration_track, mix, write_music
from .config import RuntimePaths, VideoSpec
from .fallback_planner import build_fallback_plan
from .llm import LLMClient, LLMUnavailable
from .logging_utils import get_logger, stage
from .planner import Planner, fit_duration
from .render.scenes import SceneRenderer
from .sandbox import Sandbox
from .scene import (
    CodeBlock,
    Plan,
    Scene,
    TerminalBlock,
    TerminalLine,
    _bullets_from_narration,
    strip_numeric_claims,
)
from .stock import StockLibrary
from .render.style import style_for
from .theme import Theme
from .tts import Narrator

log = get_logger("ytauto.pipeline")

ANIM_FPS = 30
CROSSFADE = 0.45
TAIL_PADDING = 0.3


@dataclass
class PipelineResult:
    output: Path
    duration: float
    size_mb: float
    plan: Plan
    artifacts: list[Path] = field(default_factory=list)
    engines: dict[str, str] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


class Pipeline:
    def __init__(self, spec: VideoSpec, paths: RuntimePaths):
        self.spec = spec
        self.paths = paths
        self.style = style_for(spec.category)
        self.theme = Theme(spec.width, spec.height, paths.fonts, style=self.style)
        self.sandbox = Sandbox(paths.work / "sandbox", enabled=spec.allow_code_execution)
        self.stock = StockLibrary(paths.cache, enabled=spec.use_stock_footage)
        self.narrator = Narrator(
            paths.models, paths.cache, voice=spec.voice, speed=spec.speech_speed
        )
        self.llm = LLMClient(preferred=spec.llm_provider)
        self.stock_assets: dict[int, object] = {}
        self.warnings: list[str] = []

    # ------------------------------------------------------------------- run
    def run(self) -> PipelineResult:
        started = time.time()
        self.spec.output_dir = self.paths.out
        self.paths.out.mkdir(parents=True, exist_ok=True)

        with stage("Planning", log):
            plan = self._build_plan()
            plan = fit_duration(
                plan,
                self.spec.target_seconds,
                self.spec.speech_speed,
                min_scenes=5 if self.spec.fmt == "shorts" else 8,
            )
        log.info("visual style: %s (backdrop=%s, transitions=%s)",
                 self.style.key, self.style.backdrop, ",".join(self.style.transitions))
        self.spec.title = plan.title
        log.info(
            "plan: %d scenes, %d words (~%.1f min), source=%s",
            len(plan.scenes), plan.total_words, plan.total_words / 2.55 / 60, plan.source,
        )

        with stage("Preparing executable demos", log):
            self._prepare_demos(plan)
        with stage("Fetching stock footage", log):
            self._prepare_stock(plan)
        with stage("Synthesising narration", log):
            durations = self._synthesise(plan)

        total = sum(durations) - CROSSFADE * (len(durations) - 1)
        starts = self._starts(durations)

        with stage("Rendering scenes", log):
            scene_files = self._render_scenes(plan, durations)
        with stage("Assembling video", log):
            master = self.paths.work / "master-video.mp4"
            try:
                video.concat_with_xfade(
                    scene_files, durations, master, self.paths.work,
                    overlap=CROSSFADE, fps=self.spec.fps, crf=self.spec.crf,
                    transitions=self.style.transitions,
                )
            except Exception as exc:  # noqa: BLE001 - fall back to hard cuts
                self.warnings.append(f"crossfade failed, using hard cuts: {exc}")
                log.warning("crossfade failed (%s); falling back to concat", exc)
                video.concat_with_fades(scene_files, master, self.paths.work)

        with stage("Mixing audio", log):
            audio_path = self._mix_audio(plan, durations, starts, total)

        with stage("Final encode", log):
            final = self.spec.output_path
            video.mux(master, audio_path, final, crf=self.spec.crf)

        duration = video.probe_duration(final)
        size_mb = final.stat().st_size / (1024 * 1024)
        artifacts = self._write_artifacts(plan, final, duration, size_mb)
        self._write_step_summary(plan, final, duration, size_mb, time.time() - started)

        return PipelineResult(
            output=final,
            duration=duration,
            size_mb=size_mb,
            plan=plan,
            artifacts=artifacts,
            engines={"tts": self.narrator.engine, "llm": self.llm.describe()},
            notes=plan.notes + self.warnings,
        )

    # ---------------------------------------------------------------- plan
    def _build_plan(self) -> Plan:
        if self.spec.skip_llm:
            log.info("SKIP_LLM is set; using the offline planner")
            return build_fallback_plan(self.spec)
        if not self.llm.configured:
            log.warning("no LLM provider configured; using the offline planner")
            return build_fallback_plan(self.spec)
        try:
            plan = Planner(self.llm, self.spec).build()
            if len(plan.scenes) < 2:
                log.warning("planner returned %d usable scenes; using the offline planner",
                            len(plan.scenes))
                self.warnings.append("planner returned no usable scenes; offline planner used")
                return build_fallback_plan(self.spec)
            return plan
        except LLMUnavailable as exc:
            log.warning("LLM planning failed (%s); using the offline planner", exc)
            self.warnings.append(f"LLM planning failed: {exc}")
            return build_fallback_plan(self.spec)
        except Exception as exc:  # noqa: BLE001 - never fail the render for a plan
            log.exception("planner crashed; using the offline planner")
            self.warnings.append(f"planner crashed: {exc}")
            return build_fallback_plan(self.spec)

    # --------------------------------------------------------------- demos
    def _prepare_demos(self, plan: Plan) -> None:
        for scene in plan.scenes:
            if scene.kind == "stat" and scene.demo and scene.demo.commands:
                self._verify_stats(scene)
                continue
            if scene.kind not in ("terminal", "api"):
                continue
            run = self.sandbox.run(scene.demo)
            if scene.kind == "terminal":
                if run.ok and run.last and run.last.exit_code == 0:
                    lines: list[TerminalLine] = []
                    for value in run.last.stdout.splitlines():
                        lines.append(TerminalLine(text=value, kind="out"))
                    for value in run.last.stderr.splitlines():
                        if value.strip():
                            lines.append(TerminalLine(text=value, kind="err"))
                    if not lines:
                        lines.append(TerminalLine(text="(no output)", kind="dim"))
                    command = scene.demo.commands[-1] if scene.demo and scene.demo.commands else ""
                    scene.terminal = TerminalBlock(
                        command=command,
                        cwd="~/demo",
                        lines=lines[:60],
                        exit_code=run.last.exit_code,
                    )
                    log.info("scene %d: captured %d real output lines", scene.id, len(lines))
                else:
                    self._downgrade_terminal(scene, run.error or "demo failed")
            elif scene.kind == "api":
                if run.http is not None:
                    scene.api = run.http
                    log.info("scene %d: captured real HTTP %s", scene.id, run.http.response_status)
                else:
                    self._downgrade_api(scene, run.error or "http demo failed")

    def _verify_stats(self, scene: Scene) -> None:
        """Keep only figures that the demo actually printed."""
        run = self.sandbox.run(scene.demo)
        printed = ""
        if run.last is not None:
            printed = f"{run.last.stdout}\n{run.last.stderr}".lower()
        verified = [stat for stat in scene.stats if stat.value.strip() and stat.value.strip().lower() in printed]
        if verified:
            scene.stats = verified
            log.info("scene %d: %d of %d figures reproduced by the demo",
                     scene.id, len(verified), len(scene.stats))
            return
        self._downgrade_stat(scene, run.error or "demo did not print the figure")

    def _downgrade_stat(self, scene: Scene, reason: str) -> None:
        log.warning("scene %d: unverified measurement (%s); showing bullets instead", scene.id, reason)
        self.warnings.append(f"scene {scene.id}: unverified measurement ({reason})")
        scene.kind = "bullets"
        scene.stats = []
        scene.narration = strip_numeric_claims(scene.narration) or self._numbers_free_narration(scene)
        if len(scene.bullets) < 2:
            scene.bullets = _bullets_from_narration(scene)

    @staticmethod
    def _numbers_free_narration(scene: Scene) -> str:
        """Describe the idea without a figure, and never mention the pipeline."""
        heading = (scene.heading or "the result").rstrip(".")
        points = [bullet.rstrip(".") for bullet in (scene.bullets or [])[:2]]
        if len(points) == 2:
            return f"Exact figures depend on the machine, so here is what matters: {points[0].lower()}, and {points[1].lower()}."
        if points:
            return f"Exact figures depend on the machine, so here is what matters: {points[0].lower()}."
        return f"Exact figures depend on the machine, so this is what {heading.lower()} comes down to."

    @staticmethod
    def _replacement_narration(scene: Scene, what: str) -> str:
        """Speak about what is on screen after a downgrade, not what failed."""
        heading = (scene.heading or "this step").rstrip(".")
        return f"Here is {what}: {heading}. Follow along and run it yourself."

    def _downgrade_terminal(self, scene: Scene, reason: str) -> None:
        log.warning("scene %d: terminal demo failed (%s); showing code instead", scene.id, reason)
        self.warnings.append(f"scene {scene.id}: terminal demo failed ({reason})")
        code = None
        if scene.demo and scene.demo.files:
            first = scene.demo.files[0]
            language = Path(first.path).suffix.lstrip(".") or "text"
            code = CodeBlock(language=language, filename=first.path, content=first.content)
        if scene.code and scene.code.content:
            code = scene.code
        if code is not None:
            scene.kind = "code"
            scene.code = code
            scene.terminal = None
            scene.narration = self._replacement_narration(scene, "the code behind this step")
        else:
            scene.kind = "bullets"
            scene.bullets = _bullets_from_narration(scene)
            scene.narration = self._replacement_narration(scene, "the key points of this step")
        scene.demo = None

    def _downgrade_api(self, scene: Scene, reason: str) -> None:
        log.warning("scene %d: API demo failed (%s); using a diagram/bullets", scene.id, reason)
        self.warnings.append(f"scene {scene.id}: API demo failed ({reason})")
        if scene.diagram and len(scene.diagram.nodes) >= 2:
            scene.kind = "diagram"
            scene.narration = self._replacement_narration(scene, "the request path as a diagram")
        else:
            scene.kind = "bullets"
            scene.bullets = _bullets_from_narration(scene)
            scene.narration = self._replacement_narration(scene, "the key points of this call")
        scene.api = None
        scene.demo = None

    # --------------------------------------------------------------- stock
    def _prepare_stock(self, plan: Plan) -> None:
        for scene in plan.scenes:
            if scene.kind != "stock":
                continue
            clip = self.stock.search(scene.stock.query if scene.stock else "")
            if clip is None:
                log.info("scene %d: no stock footage, rendering motion graphics", scene.id)
                scene.kind = "bullets"
                scene.bullets = _bullets_from_narration(scene)
                continue
            self.stock_assets[scene.id] = clip
            if scene.stock:
                scene.stock.credit = clip.credit
                scene.stock.clip_id = clip.clip_id
        if self.stock.credits:
            plan.credits.extend(self.stock.credits)

    # ----------------------------------------------------------------- tts
    def _synthesise(self, plan: Plan) -> list[float]:
        audio_dir = self.paths.work / "audio"
        audio_dir.mkdir(parents=True, exist_ok=True)
        durations: list[float] = []
        for index, scene in enumerate(plan.scenes, start=1):
            path = audio_dir / f"scene-{index:03d}.wav"
            started = time.time()
            duration = self.narrator.synth(scene.narration, path)
            scene.audio_path = str(path)
            scene.duration = duration + CROSSFADE + TAIL_PADDING
            durations.append(scene.duration)
            log.info(
                "scene %d/%d narration %.1fs (synth %.1fs)",
                index, len(plan.scenes), duration, time.time() - started,
            )
        return durations

    def _starts(self, durations: list[float]) -> list[float]:
        starts: list[float] = []
        cursor = 0.0
        for index, duration in enumerate(durations):
            starts.append(cursor)
            cursor += duration - CROSSFADE
        return starts

    # --------------------------------------------------------------- render
    def _render_scenes(self, plan: Plan, durations: list[float]) -> list[Path]:
        scenes_dir = self.paths.work / "scenes"
        scenes_dir.mkdir(parents=True, exist_ok=True)
        files: list[Path] = []
        total = len(plan.scenes)
        for index, (scene, duration) in enumerate(zip(plan.scenes, durations)):
            out = scenes_dir / f"scene-{index:03d}.mp4"
            started = time.time()
            renderer = SceneRenderer(self.theme, self.spec, plan, scene, index, total)
            clip = self.stock_assets.get(scene.id)
            try:
                if scene.kind == "stock" and clip is not None:
                    overlay_path = scenes_dir / f"overlay-{index:03d}.png"
                    renderer.stock_overlay().save(overlay_path)
                    video.scene_from_stock(
                        clip.path, overlay_path, duration, out,
                        width=self.spec.width, height=self.spec.height,
                        fps=self.spec.fps, crf=min(self.spec.crf, 20),
                    )
                elif renderer.animated:
                    frame_count = max(2, math.ceil(duration * ANIM_FPS))
                    video.scene_from_frame_stream(
                        lambda t, r=renderer, d=duration: r.draw(t, t * d),
                        frame_count, out,
                        width=self.spec.width, height=self.spec.height,
                        anim_fps=ANIM_FPS, fps=self.spec.fps, crf=min(self.spec.crf, 20),
                    )
                else:
                    still = scenes_dir / f"still-{index:03d}.png"
                    renderer.draw(1.0, duration).convert("RGB").save(still, compress_level=3)
                    video.scene_from_still(
                        still, duration, out,
                        width=self.spec.width, height=self.spec.height,
                        fps=self.spec.fps, index=index, crf=min(self.spec.crf, 20),
                    )
            except Exception as exc:  # noqa: BLE001 - one bad scene must not kill the video
                log.error("scene %d render failed: %s", index + 1, exc)
                self.warnings.append(f"scene {index + 1} render failed: {exc}")
                fallback = Scene(
                    id=scene.id, kind="bullets", heading=scene.heading,
                    narration=scene.narration, bullets=scene.bullets or _bullets_from_narration(scene),
                    caption=scene.caption,
                )
                renderer = SceneRenderer(self.theme, self.spec, plan, fallback, index, total)
                still = scenes_dir / f"still-{index:03d}.png"
                renderer.draw(1.0, duration).convert("RGB").save(still, compress_level=3)
                video.scene_from_still(
                    still, duration, out, width=self.spec.width, height=self.spec.height,
                    fps=self.spec.fps, index=index, crf=min(self.spec.crf, 20),
                )
            files.append(out)
            log.info(
                "scene %d/%d %-8s %.1fs rendered in %.1fs",
                index + 1, total, scene.kind, duration, time.time() - started,
            )
        return files

    # ---------------------------------------------------------------- audio
    def _mix_audio(self, plan: Plan, durations: list[float], starts: list[float],
                   total: float) -> Path:
        audio_dir = self.paths.work / "audio"
        track = build_narration_track(
            [
                (Path(scene.audio_path), starts[i] + CROSSFADE)
                for i, scene in enumerate(plan.scenes)
                if scene.audio_path
            ],
            total,
            audio_dir / "narration-track.wav",
        )
        music = None
        if self.spec.background_music:
            try:
                music = write_music(total, audio_dir / "music.wav", seed=self.spec.seed)
            except Exception as exc:  # noqa: BLE001 - music is decorative
                log.warning("music generation failed, rendering without it: %s", exc)
        return mix(track, music, audio_dir / "final-mix.wav")

    # ------------------------------------------------------------- artifacts
    def _write_artifacts(self, plan: Plan, final: Path, duration: float,
                         size_mb: float) -> list[Path]:
        base = final.with_suffix("")
        artifacts: list[Path] = []

        plan_path = base.with_name(base.name + "-plan.json")
        plan_path.write_text(
            json.dumps(plan.model_dump(exclude={"scenes": {"__all__": {"audio_path", "video_path"}}}),
                       indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        artifacts.append(plan_path)

        credits = base.with_name(base.name + "-credits.txt")
        lines = [
            "YtAuto credits",
            "==============",
            "",
            "Narration: Kokoro TTS (Apache-2.0 model weights, local inference).",
            "Music: procedurally generated by YtAuto (original, royalty-free).",
            "Visuals: motion graphics rendered locally by YtAuto.",
            "",
            "Stock footage (Pixabay licence, free for commercial use, no attribution required):",
        ]
        if plan.credits:
            lines.extend(f"- {credit}" for credit in plan.credits)
        else:
            lines.append("- none used")
        lines.extend([
            "",
            "Demo programs and terminal output in this video were executed live during",
            "the render. No output was written by a language model.",
        ])
        credits.write_text("\n".join(lines) + "\n", encoding="utf-8")
        artifacts.append(credits)

        summary = base.with_name(base.name + "-summary.txt")
        summary.write_text(self._summary_text(plan, final, duration, size_mb), encoding="utf-8")
        artifacts.append(summary)

        preview = base.with_name(base.name + "-preview.jpg")
        frame = video.thumbnail(final, preview, at=min(3.0, max(0.5, duration / 3)))
        if frame:
            artifacts.append(frame)
        return artifacts

    def _summary_text(self, plan: Plan, final: Path, duration: float, size_mb: float) -> str:
        kinds: dict[str, int] = {}
        for scene in plan.scenes:
            kinds[scene.kind] = kinds.get(scene.kind, 0) + 1
        lines = [
            f"Title: {plan.title}",
            f"File: {final.name}",
            f"Format: {self.spec.fmt} {self.spec.width}x{self.spec.height} ({self.spec.aspect})",
            f"Duration: {duration / 60:.2f} min ({duration:.0f}s)",
            f"Size: {size_mb:.1f} MB",
            f"Scenes: {len(plan.scenes)} ({', '.join(f'{k}={v}' for k, v in sorted(kinds.items()))})",
            f"Voice: {self.spec.voice} @ {self.spec.speech_speed:.2f}x",
            f"TTS engine: {self.narrator.engine}",
            f"Music: {'procedural' if self.spec.background_music else 'off'}",
            f"LLM: {self.llm.describe()}",
        ]
        if plan.notes:
            lines.append("Notes:")
            lines.extend(f"- {note}" for note in plan.notes[:20])
        return "\n".join(lines) + "\n"

    def _write_step_summary(self, plan: Plan, final: Path, duration: float,
                            size_mb: float, elapsed: float) -> None:
        target = os.environ.get("GITHUB_STEP_SUMMARY")
        text = self._summary_text(plan, final, duration, size_mb)
        text += f"\nRender time: {elapsed / 60:.1f} min\n"
        log.info("\n%s", text)
        if target:
            try:
                with open(target, "a", encoding="utf-8") as handle:
                    handle.write("### YtAuto render\n\n```\n" + text + "```\n")
            except OSError:
                pass
