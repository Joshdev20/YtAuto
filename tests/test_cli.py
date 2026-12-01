from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from ytauto import cli


def _fake_result(tmp: Path):
    return SimpleNamespace(
        output=tmp / "video.mp4",
        duration=12.5,
        size_mb=1.5,
        plan=SimpleNamespace(scenes=[1, 2, 3], title="Queues"),
        artifacts=[tmp / "video-plan.json"],
        notes=[],
    )


def test_environment_configures_the_run(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("VIDEO_TOPIC", "How queues work")
    monkeypatch.setenv("VIDEO_FORMAT", "shorts")
    monkeypatch.setenv("VIDEO_QUALITY", "720p")
    monkeypatch.setenv("VIDEO_SECONDS", "30")
    monkeypatch.setenv("VIDEO_VOICE", "af_heart")
    monkeypatch.setenv("BACKGROUND_MUSIC", "false")
    monkeypatch.setenv("USE_STOCK_FOOTAGE", "false")
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path))
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)

    captured = {}

    class FakePipeline:
        def __init__(self, spec, paths):
            captured["spec"] = spec

        def run(self):
            return _fake_result(tmp_path)

    monkeypatch.setattr(cli, "Pipeline", FakePipeline)
    monkeypatch.setattr(cli, "check_environment", lambda: None)

    assert cli.main(["--json"]) == 0
    spec = captured["spec"]
    assert spec.fmt == "shorts"
    assert (spec.width, spec.height) == (720, 1280)
    assert spec.target_seconds == 30
    assert spec.voice == "af_heart"
    assert spec.background_music is False
    assert spec.use_stock_footage is False


def test_flags_override_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("VIDEO_TOPIC", "ignored")
    monkeypatch.setenv("VIDEO_FORMAT", "shorts")
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path))
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)

    captured = {}

    class FakePipeline:
        def __init__(self, spec, paths):
            captured["spec"] = spec

        def run(self):
            return _fake_result(tmp_path)

    monkeypatch.setattr(cli, "Pipeline", FakePipeline)
    monkeypatch.setattr(cli, "check_environment", lambda: None)

    assert cli.main(["--topic", "Long form topic", "--format", "long", "--seconds", "300"]) == 0
    spec = captured["spec"]
    assert spec.fmt == "long"
    assert spec.topic == "Long form topic"
    assert spec.target_seconds == 300


def test_missing_input_returns_error(monkeypatch, tmp_path):
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path))
    monkeypatch.delenv("VIDEO_TOPIC", raising=False)
    monkeypatch.delenv("VIDEO_SCRIPT", raising=False)
    monkeypatch.setattr(cli, "check_environment", lambda: None)
    assert cli.main([]) == 2
