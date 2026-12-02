from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from ytauto.audio import SR, generate_music
from ytauto.sandbox import Sandbox
from ytauto.scene import DemoFile, DemoSpec, ServerSpec, HttpDemo
from ytauto.tts import normalise_for_speech


def test_music_is_stereo_and_bounded():
    audio = generate_music(3.0)
    assert audio.shape[1] == 2
    assert audio.shape[0] >= int(3.0 * SR)
    assert np.abs(audio).max() <= 0.75
    assert np.abs(audio).max() > 0.05


def test_music_is_deterministic():
    first = generate_music(2.0, seed=11)
    second = generate_music(2.0, seed=11)
    assert np.array_equal(first, second)


def test_speech_normalisation_expands_abbreviations():
    spoken = normalise_for_speech("Use HTTP e.g. with JSON, i.e. a payload -> done")
    assert "e.g." not in spoken
    assert "->" not in spoken
    assert "H T T P" in spoken


def test_sandbox_captures_real_output(tmp_path: Path):
    sandbox = Sandbox(tmp_path)
    demo = DemoSpec(
        files=[DemoFile(path="main.py", content="print(6 * 7)")],
        commands=["python3 main.py"],
    )
    run = sandbox.run(demo)
    assert run.ok
    assert run.last is not None
    assert run.last.stdout.strip() == "42"


def test_sandbox_rejects_dangerous_commands(tmp_path: Path):
    sandbox = Sandbox(tmp_path)
    demo = DemoSpec(files=[DemoFile(path="x.py", content="print(1)")], commands=["rm -rf /tmp"])
    run = sandbox.run(demo)
    assert not run.ok
    assert run.last is not None
    assert run.last.exit_code == 126


def test_sandbox_serves_http(tmp_path: Path):
    sandbox = Sandbox(tmp_path)
    server = (
        "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
        "import json\n"
        "class H(BaseHTTPRequestHandler):\n"
        "    def do_GET(self):\n"
        "        body = json.dumps({'ok': True}).encode()\n"
        "        self.send_response(200)\n"
        "        self.send_header('Content-Type', 'application/json')\n"
        "        self.send_header('Content-Length', str(len(body)))\n"
        "        self.end_headers()\n"
        "        self.wfile.write(body)\n"
        "    def log_message(self, *a):\n"
        "        pass\n"
        "HTTPServer(('127.0.0.1', 8137), H).serve_forever()\n"
    )
    demo = DemoSpec(
        files=[DemoFile(path="server.py", content=server)],
        server=ServerSpec(command="python3 server.py", port=8137, ready_path="/health"),
        http=HttpDemo(method="GET", path="/health"),
    )
    run = sandbox.run(demo)
    assert run.http is not None
    assert run.http.response_status == 200
    assert run.http.response_body == {"ok": True}


def test_sandbox_timeout_is_bounded(tmp_path: Path):
    sandbox = Sandbox(tmp_path)
    demo = DemoSpec(
        files=[DemoFile(path="spin.py", content="while True:\n    pass")],
        commands=["python3 spin.py"],
    )
    run = sandbox.run(demo)
    assert not run.ok
    assert run.last is not None
    assert run.last.exit_code != 0
    assert run.last.duration < 45


import pytest as _pytest

from ytauto.demos import DEMOS, find_demos


@_pytest.mark.parametrize("demo", DEMOS, ids=[demo.key for demo in DEMOS])
def test_bundled_demo_runs(demo, tmp_path):
    sandbox = Sandbox(tmp_path)
    run = sandbox.run(
        DemoSpec(files=[DemoFile(path=demo.filename, content=demo.code)], commands=[demo.command])
    )
    assert run.ok, run.last.stderr if run.last else "no result"
    assert run.last is not None and run.last.stdout.strip()


def test_demo_matching_prefers_specific_keywords():
    assert [demo.key for demo in find_demos("How Python decorators work")] == ["decorators"]
    assert "queue" in [demo.key for demo in find_demos("Kafka queues and backpressure")]
    assert find_demos("Docker containers") == []


def test_stat_figure_must_appear_in_the_captured_output(tmp_path):
    """A review number survives only when the demo printed that exact figure."""
    from types import SimpleNamespace

    from ytauto.pipeline import Pipeline
    from ytauto.scene import DemoFile, DemoSpec, Scene, StatItem

    sandbox = Sandbox(tmp_path / "work")
    pipeline = SimpleNamespace(sandbox=sandbox, warnings=[], _verify_stats=None, _downgrade_stat=None)
    pipeline._verify_stats = Pipeline._verify_stats.__get__(pipeline)
    pipeline._downgrade_stat = Pipeline._downgrade_stat.__get__(pipeline)

    good = Scene(
        kind="stat",
        heading="Measured",
        narration="The search took 0.04s across the workspace.",
        stats=[StatItem(value="0.04s", label="search time")],
        demo=DemoSpec(
            files=[DemoFile(path="bench.py", content="print('search took 0.04s')")],
            commands=["python3 bench.py"],
        ),
    )
    bad = Scene(
        kind="stat",
        heading="Unmeasured",
        narration="The search took 0.01s across the workspace. It skipped vendor folders.",
        stats=[StatItem(value="0.01s", label="search time")],
        demo=DemoSpec(
            files=[DemoFile(path="bench.py", content="print('no timing here')")],
            commands=["python3 bench.py"],
        ),
    )

    pipeline._verify_stats(good)
    pipeline._verify_stats(bad)

    assert good.kind == "stat" and good.stats[0].value == "0.04s"
    assert bad.kind == "bullets"
    assert bad.stats == []
    assert "0.01s" not in bad.narration


def test_terminal_downgrade_speaks_about_the_code_on_screen(tmp_path):
    """Narration that described captured output must not survive its absence."""
    from types import SimpleNamespace

    from ytauto.pipeline import Pipeline
    from ytauto.scene import CodeBlock, DemoFile, DemoSpec, Scene, TerminalBlock

    sandbox = Sandbox(tmp_path / "work")
    pipeline = SimpleNamespace(sandbox=sandbox, warnings=[], _downgrade_terminal=None)
    pipeline._downgrade_terminal = Pipeline._downgrade_terminal.__get__(pipeline)
    pipeline._replacement_narration = Pipeline._replacement_narration

    scene = Scene(
        kind="terminal",
        heading="Run the search",
        narration="The terminal prints the matching file paths and line numbers.",
        demo=DemoSpec(files=[DemoFile(path="main.py", content="print('hi')")], commands=["python3 main.py"]),
        terminal=TerminalBlock(command="python3 main.py"),
        code=CodeBlock(language="python", filename="main.py", content="print('hi')"),
    )

    pipeline._downgrade_terminal(scene, "exit code 1")

    assert scene.kind == "code"
    assert "prints the matching file paths" not in scene.narration
    assert "code" in scene.narration
    assert "Run the search" in scene.narration
