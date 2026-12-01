"""Run model-written demo projects and capture their real output.

Security posture: generated code is untrusted. It runs in a throw-away directory,
with a minimal environment (no secrets, no tokens), strict resource limits, a hard
timeout, and a command allow-list. The runner itself is ephemeral. Network access
is left available only because API demos need a loopback server; nothing from the
job environment is exposed to the child process.
"""

from __future__ import annotations

import os
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

import requests

from .logging_utils import get_logger
from .scene import DemoSpec, HttpDemo

log = get_logger("ytauto.sandbox")

ALLOWED_COMMAND = re.compile(r"^(python3?|node|bash|sh)(\s|$)")
FORBIDDEN = re.compile(
    r"\b(pip3?|npm|npx|yarn|apt-get|apt|curl|wget|git|sudo|docker|ssh|scp|mkfs)\b|"
    r"\brm\s+-rf\b|\bdd\s+if=|\bchmod\s+777\b|>[^&]|&&|\|\||;|`|\$\("
)
MAX_FILES = 10
MAX_FILE_BYTES = 40_000
MAX_OUTPUT_LINES = 60
MAX_OUTPUT_CHARS = 6000


@dataclass
class CommandResult:
    command: str
    stdout: str = ""
    stderr: str = ""
    exit_code: int = 0
    duration: float = 0.0


@dataclass
class DemoRun:
    ok: bool = False
    files: dict[str, str] = field(default_factory=dict)
    results: list[CommandResult] = field(default_factory=list)
    http: HttpDemo | None = None
    error: str = ""

    @property
    def last(self) -> CommandResult | None:
        return self.results[-1] if self.results else None


def _truncate(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    if len(lines) > MAX_OUTPUT_LINES:
        lines = lines[: MAX_OUTPUT_LINES - 1] + ["…"]
    text = "\n".join(lines)
    return text[:MAX_OUTPUT_CHARS]


def _limits() -> None:  # pragma: no cover - runs in the child process
    import resource

    resource.setrlimit(resource.RLIMIT_CPU, (25, 25))
    resource.setrlimit(resource.RLIMIT_AS, (1_500_000_000, 1_500_000_000))
    resource.setrlimit(resource.RLIMIT_NOFILE, (256, 256))
    try:
        resource.setrlimit(resource.RLIMIT_NPROC, (128, 128))
    except (ValueError, OSError):
        pass


def _clean_env(workdir: Path) -> dict[str, str]:
    return {
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "HOME": str(workdir),
        "TMPDIR": str(workdir / ".tmp"),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONUNBUFFERED": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONIOENCODING": "utf-8",
        "NO_COLOR": "1",
        "TERM": "dumb",
    }


def _safe_path(workdir: Path, relative: str) -> Path:
    relative = relative.strip().lstrip("/")
    target = (workdir / relative).resolve()
    if not str(target).startswith(str(workdir.resolve())):
        raise ValueError(f"unsafe demo path: {relative}")
    return target


def _port_open(port: int, host: str = "127.0.0.1") -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.4)
        return sock.connect_ex((host, port)) == 0


class Sandbox:
    def __init__(self, root: Path, enabled: bool = True):
        self.root = root
        self.enabled = enabled
        root.mkdir(parents=True, exist_ok=True)

    def run(self, demo: DemoSpec | None) -> DemoRun:
        if demo is None:
            return DemoRun(error="no demo")
        if not self.enabled:
            return DemoRun(error="code execution disabled")
        if len(demo.files) > MAX_FILES:
            return DemoRun(error="too many files")
        commands = [c for c in demo.commands if c.strip()]
        if not commands and demo.server is None:
            return DemoRun(error="no commands")

        workdir = Path(tempfile.mkdtemp(prefix="demo-", dir=self.root))
        (workdir / ".tmp").mkdir(exist_ok=True)
        run = DemoRun()
        try:
            for file in demo.files:
                content = file.content
                if len(content.encode("utf-8")) > MAX_FILE_BYTES:
                    return DemoRun(error="file too large")
                target = _safe_path(workdir, file.path)
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content, encoding="utf-8")
                run.files[file.path] = content

            for command in commands[:3]:
                result = self._run_command(workdir, command)
                run.results.append(result)
                if result.exit_code != 0:
                    break

            if demo.server is not None and demo.http is not None:
                run.http = self._run_http(workdir, demo)
                if run.http is None:
                    run.error = "server or request failed"
            run.ok = bool(run.results) and run.results[-1].exit_code == 0
            if run.http is not None:
                run.ok = True
            return run
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    def _run_command(self, workdir: Path, command: str) -> CommandResult:
        if not ALLOWED_COMMAND.match(command.strip()) or FORBIDDEN.search(command):
            return CommandResult(command=command, stderr="command rejected by policy", exit_code=126)
        started = time.time()
        try:
            process = subprocess.Popen(
                ["bash", "-lc", command],
                cwd=workdir,
                env=_clean_env(workdir),
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                start_new_session=True,
                preexec_fn=_limits,
            )
        except Exception as exc:  # noqa: BLE001
            return CommandResult(command=command, stderr=str(exc), exit_code=127)
        try:
            stdout, stderr = process.communicate(timeout=25)
        except subprocess.TimeoutExpired:
            _kill(process)
            return CommandResult(command=command, stderr="timed out", exit_code=124,
                                 duration=time.time() - started)
        return CommandResult(
            command=command,
            stdout=_truncate(stdout.decode("utf-8", "replace")),
            stderr=_truncate(stderr.decode("utf-8", "replace")),
            exit_code=process.returncode or 0,
            duration=time.time() - started,
        )

    def _run_http(self, workdir: Path, demo: DemoSpec) -> HttpDemo | None:
        server = demo.server
        http = demo.http
        if server is None or http is None:
            return None
        if not ALLOWED_COMMAND.match(server.command.strip()) or FORBIDDEN.search(server.command):
            return None
        process = subprocess.Popen(
            ["bash", "-lc", server.command],
            cwd=workdir,
            env=_clean_env(workdir),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            preexec_fn=_limits,
        )
        try:
            deadline = time.time() + max(3.0, server.startup_timeout)
            while time.time() < deadline:
                if process.poll() is not None:
                    return None
                if _port_open(server.port):
                    break
                time.sleep(0.2)
            else:
                return None
            path = http.path if http.path.startswith("/") else "/" + http.path
            url = f"http://127.0.0.1:{server.port}{path}"
            started = time.time()
            response = requests.request(
                http.method.upper(),
                url,
                headers={k: str(v) for k, v in http.headers.items()},
                json=http.body if http.body is not None else None,
                timeout=8,
            )
            latency = int((time.time() - started) * 1000)
            try:
                body = response.json()
            except ValueError:
                body = response.text[:1200]
            return HttpDemo(
                method=http.method.upper(),
                path=path,
                headers=http.headers,
                body=http.body,
                response_status=response.status_code,
                response_headers={"content-type": response.headers.get("content-type", "")},
                response_body=body,
                latency_ms=latency,
            )
        except Exception as exc:  # noqa: BLE001
            log.warning("http demo failed: %s", exc)
            return None
        finally:
            _kill(process)


def _kill(process: subprocess.Popen) -> None:
    try:
        os.killpg(os.getpgid(process.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        try:
            process.kill()
        except ProcessLookupError:
            pass
