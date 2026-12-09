"""FFmpeg assembly: scene videos, crossfades, final mux."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Sequence

from .logging_utils import get_logger

log = get_logger("ytauto.video")


class FFmpegError(RuntimeError):
    pass


def run(cmd: list[str], *, timeout: int = 3600) -> None:
    result = subprocess.run(
        cmd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL
    )
    if result.returncode != 0:
        tail = (result.stderr or "").strip().splitlines()[-12:]
        raise FFmpegError("\n".join(tail))


def probe_duration(path: Path) -> float:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True, text=True, timeout=60,
    )
    try:
        return float(result.stdout.strip())
    except ValueError:
        return 0.0


def scene_from_still(image: Path, duration: float, out: Path, *, width: int, height: int,
                     fps: int = 30, index: int = 0, crf: int = 20) -> Path:
    """Encode one still with a slow, subtle Ken Burns move."""
    frames = max(2, int(round(duration * fps)))
    zoom_end = 1.035 if index % 2 == 0 else 1.05
    x_expr = "iw/2-(iw/zoom/2)" if index % 3 else f"(iw-iw/zoom)*on/{frames}"
    filter_graph = (
        f"zoompan=z='min(1+{zoom_end - 1:.4f}*on/{frames},{zoom_end})':"
        f"x='{x_expr}':y='ih/2-(ih/zoom/2)':d=1:s={width}x{height}:fps={fps},"
        f"format=yuv420p"
    )
    run([
        "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
        "-loop", "1", "-framerate", str(fps), "-i", str(image),
        "-t", f"{duration:.3f}", "-vf", filter_graph,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
        "-tune", "stillimage", "-r", str(fps), "-an", str(out),
    ])
    return out


def scene_from_frames(frame_dir: Path, pattern: str, duration: float, out: Path, *,
                      width: int, height: int, anim_fps: int = 12, fps: int = 30,
                      crf: int = 20) -> Path:
    run([
        "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
        "-framerate", str(anim_fps), "-i", str(frame_dir / pattern),
        "-vf", f"fps={fps},format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
        "-r", str(fps), "-t", f"{duration:.3f}", "-an", str(out),
    ])
    return out


def scene_from_stock(clip: Path, overlay: Path, duration: float, out: Path, *,
                     width: int, height: int, fps: int = 30, crf: int = 20) -> Path:
    fade_out = max(0.0, duration - 0.35)
    filter_graph = (
        f"[0:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
        f"crop={width}:{height},setsar=1,fps={fps}[bg];"
        f"[bg][1:v]overlay=0:0:format=auto,"
        f"fade=t=in:st=0:d=0.35,fade=t=out:st={fade_out:.3f}:d=0.35,"
        f"format=yuv420p[v]"
    )
    run([
        "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
        "-stream_loop", "-1", "-i", str(clip),
        "-loop", "1", "-i", str(overlay),
        "-filter_complex", filter_graph, "-map", "[v]",
        "-t", f"{duration:.3f}", "-an",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
        "-r", str(fps), str(out),
    ])
    return out


def _concat_copy(files: list[Path], out: Path, work: Path) -> Path:
    list_file = work / "concat.txt"
    list_file.write_text(
        "\n".join(f"file '{path.resolve()}'" for path in files), encoding="utf-8"
    )
    run([
        "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "concat", "-safe", "0", "-i", str(list_file),
        "-c", "copy", str(out),
    ])
    return out


TRANSITIONS = ("fade", "smoothleft", "smoothup", "fade", "slideleft", "circleopen")


def _xfade_group(files: list[Path], durations: list[float], out: Path, overlap: float,
                 fps: int, crf: int,
                 transitions: Sequence[str] = TRANSITIONS) -> tuple[Path, float]:
    inputs: list[str] = []
    for path in files:
        inputs.extend(["-i", str(path)])
    filters = []
    previous = "[0:v]"
    offset = 0.0
    for index in range(1, len(files)):
        offset += durations[index - 1] - overlap
        label = f"[v{index}]"
        transition = transitions[index % len(transitions)]
        filters.append(
            f"{previous}[{index}:v]xfade=transition={transition}:duration={overlap:.3f}:"
            f"offset={max(0.0, offset):.3f}{label}"
        )
        previous = label
    filters.append(f"{previous}format=yuv420p[vout]")
    script = ";".join(filters)
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as handle:
        handle.write(script)
        script_path = handle.name
    try:
        run([
            "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error", *inputs,
            "-filter_complex_script", script_path, "-map", "[vout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
            "-r", str(fps), "-an", str(out),
        ])
    finally:
        os.unlink(script_path)
    total = sum(durations) - overlap * (len(files) - 1)
    return out, total


def _require_scenes(files: list[Path]) -> None:
    if not files:
        raise ValueError("no rendered scene files to assemble")


def concat_with_xfade(files: list[Path], durations: list[float], out: Path, work: Path, *,
                      overlap: float = 0.45, fps: int = 30, crf: int = 21,
                      transitions: Sequence[str] = TRANSITIONS) -> Path:
    """Crossfade all scenes, in batches to keep the filter graph manageable."""
    _require_scenes(files)
    if len(files) == 1:
        shutil.copyfile(files[0], out)
        return out
    if len(files) > 16:
        groups: list[tuple[Path, float]] = []
        chunk = 12
        for start in range(0, len(files), chunk):
            part_files = files[start : start + chunk]
            part_durations = durations[start : start + chunk]
            if len(part_files) == 1:
                groups.append((part_files[0], part_durations[0]))
                continue
            part_out = work / f"xfade-part-{start // chunk}.mp4"
            path, total = _xfade_group(part_files, part_durations, part_out, overlap, fps, crf,
                                       transitions)
            groups.append((path, total))
        return concat_with_xfade(
            [g[0] for g in groups], [g[1] for g in groups], out, work,
            overlap=overlap, fps=fps, crf=crf, transitions=transitions,
        )
    path, _ = _xfade_group(files, durations, out, overlap, fps, crf, transitions)
    return path


def concat_with_fades(files: list[Path], out: Path, work: Path) -> Path:
    _require_scenes(files)
    return _concat_copy(files, out, work)


def mux(video: Path, audio: Path, out: Path, *, crf: int = 21, preset: str = "medium") -> Path:
    run([
        "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(video), "-i", str(audio),
        "-map", "0:v:0", "-map", "1:a:0",
        "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
        "-shortest", "-movflags", "+faststart", str(out),
    ])
    return out


def thumbnail(video: Path, out: Path, at: float = 2.0) -> Path | None:
    """Grab a frame for the run summary (not a YouTube thumbnail)."""
    try:
        run([
            "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{at:.2f}", "-i", str(video), "-frames:v", "1", str(out),
        ])
        return out
    except FFmpegError:
        return None


def scene_from_frame_stream(render_frame, frame_count: int, out: Path, *,
                            width: int, height: int, anim_fps: int = 12,
                            fps: int = 30, crf: int = 20) -> Path:
    """Stream raw RGB frames straight into ffmpeg (avoids PNG round-trips)."""
    cmd = [
        "ffmpeg", "-nostdin", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
        "-r", str(anim_fps), "-i", "-",
        "-vf", f"fps={fps},format=yuv420p",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf),
        "-r", str(fps), "-an", str(out),
    ]
    process = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for index in range(frame_count):
            t = index / max(1, frame_count - 1)
            image = render_frame(t)
            if image.mode != "RGB":
                image = image.convert("RGB")
            if image.size != (width, height):
                image = image.resize((width, height))
            process.stdin.write(image.tobytes())
        process.stdin.close()
    except BrokenPipeError as exc:  # pragma: no cover - ffmpeg died
        process.kill()
        raise FFmpegError(f"frame stream broke: {exc}") from exc
    finally:
        if process.stdin and not process.stdin.closed:
            process.stdin.close()
    stderr = process.stderr.read().decode("utf-8", "replace") if process.stderr else ""
    code = process.wait()
    if code != 0:
        raise FFmpegError("\n".join(stderr.strip().splitlines()[-12:]))
    return out
