from __future__ import annotations

from pathlib import Path

import pytest
from PIL import ImageStat

from ytauto.config import VideoSpec
from ytauto.render.scenes import SceneRenderer
from ytauto.scene import (
    BrowserBlock,
    BrowserSpec,
    CodeBlock,
    Diagram,
    DiagramEdge,
    DiagramNode,
    HttpDemo,
    Plan,
    Scene,
    StatItem,
    TerminalBlock,
    TerminalLine,
)
from ytauto.theme import Theme

FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"


@pytest.fixture(scope="module")
def theme() -> Theme:
    spec = VideoSpec(fmt="shorts", quality="720p")
    return Theme(spec.width, spec.height, FONTS)


def _plan() -> Plan:
    return Plan(title="How queues work", subtitle="Backpressure in practice", scenes=[])


def _render(theme: Theme, scene: Scene, index: int = 0, total: int = 3):
    spec = VideoSpec(fmt="shorts", quality="720p")
    renderer = SceneRenderer(theme, spec, _plan(), scene, index, total)
    return renderer.draw(1.0, 3.0)


def _assert_content(image, theme: Theme) -> None:
    assert image.size == (theme.width, theme.height)
    deviation = ImageStat.Stat(image.convert("L")).stddev[0]
    assert deviation > 3, "frame looks blank"


def test_title(theme):
    scene = Scene(kind="title", heading="How queues work", narration="Queues absorb bursts.",
                  caption="Backpressure in practice")
    _assert_content(_render(theme, scene), theme)


def test_bullets(theme):
    scene = Scene(kind="bullets", heading="Why queues", narration="Three reasons.",
                  bullets=["Absorb traffic spikes", "Decouple producers", "Retry safely"])
    _assert_content(_render(theme, scene), theme)


def test_stat(theme):
    scene = Scene(kind="stat", heading="Throughput", narration="Numbers.",
                  stats=[StatItem(value="12k/s", label="messages", note="single node")])
    _assert_content(_render(theme, scene), theme)


def test_code(theme):
    scene = Scene(
        kind="code", heading="Producer", narration="This function publishes.",
        code=CodeBlock(language="python", filename="producer.py",
                       content="def publish(q, msg):\n    q.put(msg)\n    return True",
                       highlight_lines=[2]),
    )
    _assert_content(_render(theme, scene), theme)


def test_terminal(theme):
    scene = Scene(
        kind="terminal", heading="Run it", narration="Real output.",
        terminal=TerminalBlock(command="python3 main.py", cwd="~/demo", exit_code=0,
                               lines=[TerminalLine(text="queued 3 jobs", kind="out")]),
    )
    _assert_content(_render(theme, scene), theme)


def test_diagram(theme):
    scene = Scene(
        kind="diagram", heading="Request flow", narration="Three hops.",
        diagram=Diagram(
            direction="lr",
            nodes=[DiagramNode(id="a", label="Client", kind="client"),
                   DiagramNode(id="b", label="Queue", kind="queue"),
                   DiagramNode(id="c", label="Worker", kind="service")],
            edges=[DiagramEdge(source="a", target="b", label="push"),
                   DiagramEdge(source="b", target="c", label="pull")],
        ),
    )
    _assert_content(_render(theme, scene), theme)


def test_api(theme):
    scene = Scene(
        kind="api", heading="Health check", narration="A real response.",
        api=HttpDemo(method="GET", path="/health", response_status=200,
                     response_body={"status": "ok"}, latency_ms=12),
    )
    _assert_content(_render(theme, scene), theme)


def test_browser(theme):
    scene = Scene(
        kind="browser", heading="Dashboard", narration="The console.",
        browser=BrowserSpec(url="https://console.example.dev", blocks=[
            BrowserBlock(type="heading", text="Deployments"),
            BrowserBlock(type="text", text="Every push to main triggers a build."),
        ]),
    )
    _assert_content(_render(theme, scene), theme)


def test_outro(theme):
    scene = Scene(kind="outro", heading="Recap", narration="That is the shape.",
                  bullets=["Absorb", "Decouple", "Retry"])
    _assert_content(_render(theme, scene, index=2, total=3), theme)


def test_long_form_layout(theme):
    spec = VideoSpec(fmt="long", quality="720p")
    long_theme = Theme(spec.width, spec.height, FONTS)
    scene = Scene(kind="code", heading="Handler", narration="A handler.",
                  code=CodeBlock(language="python", filename="app.py",
                                 content="def handler(req):\n    return 200"))
    renderer = SceneRenderer(long_theme, spec, _plan(), scene, 1, 4)
    image = renderer.draw(1.0, 2.0)
    assert image.size == (1280, 720)
