"""Renderers for non-code scenes: title, section, bullets, stats, diagrams,
API request/response, browser motion graphics and stock-footage overlays."""

from __future__ import annotations

import math
from typing import Sequence

from PIL import Image, ImageChops, ImageDraw

from ..scene import BrowserBlock, DiagramEdge, DiagramNode, Scene
from ..render import motion as mot
from ..theme import Theme, clamp01, ease, track_gap
from .draw import (
    arrow_head,
    bezier,
    bezier_points,
    blend,
    new_layer,
    pill,
    pretty_json,
    rgba,
    rounded,
    fit_text,
    shorten,
    text,
    text_center,
)
from .frame import Frame


def _type_scale(theme: Theme) -> float:
    """Extra type size for 16:9 frames.

    The same pixel height is a much smaller share of a 1080-tall frame than of a
    1920-tall one, so horizontal scenes need larger text to stay readable.
    """
    return 1.0 if theme.vertical else 1.45


def _stagger(t: float, index: int, count: int, spread: float = 0.45) -> float:
    if count <= 1:
        return clamp01(t / 0.3)
    start = spread * index / max(1, count - 1)
    return clamp01((t - start) / 0.28)


# --------------------------------------------------------------------- title
def render_title(frame: Frame, t: float, clock: float, canvas: Image.Image) -> Image.Image:
    theme = frame.theme
    style = theme.style
    x0, y0, x1, y1 = frame.content
    width = x1 - x0
    height = y1 - y0
    img = canvas
    layer, draw = new_layer(img.size)

    # Skewed colour slabs behind the type, sliding in from opposite edges.
    slab_in = mot.spring(clamp01(t / 0.75), damping=4.5, frequency=6.0)
    for index, (color, alpha, skew, offset, share) in enumerate((
        (theme.palette.accent, 26, 0.3, 0.0, 0.55),
        (theme.palette.accent2, 16, -0.24, 0.38, 0.45),
    )):
        slide = int((1 - slab_in) * width * (0.7 if index == 0 else -0.7))
        left = x0 + int(width * offset) + slide
        top = y0 - theme.px(104) + index * theme.px(30)
        band = theme.px(30 if not theme.vertical else 44)
        right = left + int(width * share)
        draw.polygon(
            [(left, top), (right, top), (right - int(band * skew), top + band),
             (left - int(band * skew), top + band)],
            fill=rgba(color, alpha),
        )

    # Instrument rings: slow arcs with an orbiting dot, for depth.
    ring_cx = x0 + width * 0.84
    ring_cy = y0 + height * (0.14 if theme.vertical else 0.18)
    for index in range(3):
        radius = theme.px(48 + index * 40)
        start_angle = (clock * (16 + index * 6) + index * 55) % 360
        draw.arc(
            [ring_cx - radius, ring_cy - radius, ring_cx + radius, ring_cy + radius],
            start=start_angle, end=start_angle + 200,
            fill=rgba(theme.palette.accent if index % 2 == 0 else theme.palette.accent2,
                      48 - index * 10),
            width=max(1, theme.px(1.4)),
        )
    orbit = math.radians(clock * 34)
    dot_x = ring_cx + math.cos(orbit) * theme.px(128)
    dot_y = ring_cy + math.sin(orbit) * theme.px(128)
    draw.ellipse([dot_x - theme.px(4), dot_y - theme.px(4), dot_x + theme.px(4), dot_y + theme.px(4)],
                 fill=rgba(theme.palette.accent, 200))

    # Kicker chip with a pulse on arrival.
    kicker = (frame.scene.heading or "TECHNICAL EXPLAINER").upper()
    kicker_font = theme.mono(15 if theme.vertical else 17)
    advance = kicker_font.getlength("M") + track_gap(kicker_font, 0.2)
    max_chars = max(12, int(width * 0.9 / max(1.0, advance)))
    kick = clamp01(t / 0.32)
    chip_pad = theme.px(14)
    label = shorten(kicker, max_chars)
    chip_w = kicker_font.getlength(label) + track_gap(kicker_font, 0.2) * len(label) + chip_pad * 2
    chip_x = x0 + (1 - mot.out_cubic(kick)) * theme.px(36)
    chip_y = y0 + theme.px(6)
    draw.rounded_rectangle(
        [chip_x, chip_y, chip_x + chip_w * mot.out_cubic(kick), chip_y + theme.px(34)],
        radius=theme.px(17), fill=rgba(theme.palette.accent, int(30 * kick)),
        outline=rgba(theme.palette.accent, int(120 * kick)), width=1,
    )
    theme.tracked(draw, (chip_x + chip_pad, chip_y + theme.px(8)), label, kicker_font,
                  rgba(theme.palette.accent, int(255 * kick)), 0.2)
    mot.pulse_ring(draw, (chip_x + theme.px(6), chip_y + theme.px(17)),
                   theme.px(9), (t - 0.05) / 0.6, theme.palette.accent)

    # Headline.
    title = frame.plan_title or frame.scene.heading or "Technical Explainer"
    font, lines = theme.fit_heading(
        title, width * 0.98, max_lines=4, start=132 if theme.vertical else 108, minimum=54
    )
    line_h = int(font.size * 1.14)
    block_h = line_h * len(lines)
    centre = 0.42 if theme.vertical else 0.42
    start_y = y0 + int((y1 - y0) * centre) - block_h // 2
    word_total = sum(len(line.split(" ")) for line in lines)
    first = 0
    for index, line in enumerate(lines):
        mot.kinetic_line(
            layer, (x0, start_y + index * line_h), line, font, theme.palette.text,
            t, first, word_total, spread=0.26, rise=style.rise * 1.3,
            overshoot=style.spring, accent=theme.palette.accent,
            rotate=1.1 if style.key in ("story", "career", "news") else 0.5,
            trail=0.5,
        )
        first += len(line.split(" "))

    # Light sweep across the headline once it has landed.
    mot.shine(layer, (x0 - theme.px(10), start_y - theme.px(10),
                      x1, start_y + block_h + theme.px(10)),
              (t - 0.45) / 0.4, alpha=22, width=0.2)

    rule_y = start_y + block_h + theme.px(26)
    rule_w = int(width * 0.34 * mot.spring(clamp01((t - 0.18) / 0.6), damping=5, frequency=7))
    draw.rounded_rectangle([x0, rule_y, x0 + max(2, rule_w), rule_y + theme.px(6)],
                           radius=3, fill=rgba(theme.palette.accent, 255))
    tail = int(theme.px(64) * mot.out_quint(clamp01((t - 0.34) / 0.5)))
    if tail:
        draw.rounded_rectangle([x0 + rule_w + theme.px(12), rule_y + theme.px(2),
                                x0 + rule_w + theme.px(12) + tail, rule_y + theme.px(4)],
                               radius=1, fill=rgba(theme.palette.accent2, 220))

    subtitle = frame.scene.caption or frame.spec.topic
    if subtitle:
        sub_font = theme.sans(31 if theme.vertical else 34)
        sub_lines = theme.wrap(subtitle, sub_font, width * 0.84)[:2]
        if sub_lines:
            text_layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
            tdraw = ImageDraw.Draw(text_layer)
            for index, line in enumerate(sub_lines):
                tdraw.text((x0, rule_y + theme.px(24) + index * int(sub_font.size * 1.4)),
                           line, font=sub_font, fill=rgba(theme.palette.muted, 255))
            reveal = clamp01((t - 0.3) / 0.45)
            mot.reveal(layer, text_layer, (0, 0), reveal)

    meta_font = theme.mono(12 if not theme.vertical else 11)
    meta = f"{style.key.upper()}   {fmt_label(theme)}"
    theme.tracked(draw, (x0, y1 - theme.px(22)), meta, meta_font,
                  rgba(theme.palette.dim, 170), 0.2)

    img.alpha_composite(layer)
    return img


def fmt_label(theme: Theme) -> str:
    return "9:16" if theme.vertical else "16:9"


# ------------------------------------------------------------------- section
def render_section(frame: Frame, t: float, clock: float, canvas: Image.Image) -> Image.Image:
    theme = frame.theme
    x0, y0, x1, y1 = frame.content
    width = x1 - x0
    layer, draw = new_layer(canvas.size)

    number = f"{frame.index:02d}"
    num_font = theme.bold(210 if theme.vertical else 190)
    num_appear = clamp01(t / 0.45)
    draw.text(
        (x0 - theme.px(6) + (1 - mot.out_cubic(num_appear)) * theme.px(40), y0 + theme.px(10)),
        number,
        font=num_font,
        fill=rgba(theme.palette.accent, int(24 + 46 * num_appear)),
    )

    heading = frame.scene.heading or ""
    font, lines = theme.fit_heading(heading, width * 0.92, max_lines=3, start=78, minimum=40)
    line_h = int(font.size * 1.18)
    top = y0 + int((y1 - y0) * 0.42) - (line_h * len(lines)) // 2
    word_total = sum(len(line.split(" ")) for line in lines)
    first = 0
    for index, line in enumerate(lines):
        mot.pop_line(layer, (x0, top + index * line_h), line, font, theme.palette.text,
                     t, first, word_total, spread=0.4, rise=26)
        first += len(line.split(" "))

    summary = frame.scene.caption or (frame.scene.bullets[0] if frame.scene.bullets else "")
    if summary:
        rule_y = top + line_h * len(lines) + theme.px(22)
        rule_w = int(theme.px(56) * mot.out_quint(clamp01((t - 0.2) / 0.55)))
        draw.rectangle([x0, rule_y, x0 + max(2, rule_w), rule_y + theme.px(5)],
                       fill=rgba(theme.palette.accent, 255))
        appear = clamp01((t - 0.24) / 0.4)
        sub_font = theme.sans(31 if theme.vertical else 34)
        sub_lines = theme.wrap(summary, sub_font, width * 0.82)[:2]
        for index, line in enumerate(sub_lines):
            draw.text(
                (x0, rule_y + theme.px(24) + index * int(sub_font.size * 1.4)),
                line,
                font=sub_font,
                fill=rgba(theme.palette.muted, int(255 * appear)),
            )
    canvas.alpha_composite(layer)
    return canvas


# ------------------------------------------------------------------- bullets
def render_bullets(frame: Frame, t: float, clock: float, canvas: Image.Image) -> Image.Image:
    theme = frame.theme
    style = theme.style
    x0, y0, x1, y1 = frame.content
    width = x1 - x0
    height = y1 - y0
    layer, draw = new_layer(canvas.size)

    heading = frame.scene.heading or "Key points"
    head_font, head_lines = theme.fit_heading(heading, width, max_lines=2, start=58, minimum=34)
    head_line_h = int(head_font.size * 1.2)
    word_total = sum(len(line.split(" ")) for line in head_lines)
    first = 0
    for index, line in enumerate(head_lines):
        mot.kinetic_line(layer, (x0, y0 + index * head_line_h), line, head_font,
                         theme.palette.text, t, first, word_total, spread=0.28,
                         rise=style.rise, overshoot=style.spring,
                         accent=theme.palette.accent)
        first += len(line.split(" "))
    head_h = head_line_h * len(head_lines)

    bullets = frame.scene.bullets[:4]
    if not bullets:
        canvas.alpha_composite(layer)
        return canvas

    badge_r = theme.px(22 if theme.vertical else 20)
    pad_x = theme.px(26 if theme.vertical else 30)
    pad_y = theme.px(20 if theme.vertical else 18)
    text_x = x0 + pad_x + badge_r * 2 + theme.px(20)
    max_text_w = x1 - text_x - pad_x
    block_top = y0 + head_h + theme.px(38 if not theme.vertical else 28)
    available = y1 - block_top

    # Largest type that fits the whole list, same approach as before but with
    # card padding included in the measurement.
    layout = None
    for base in range(22, 64, 2):
        font = theme.sans(base)
        line_h = int(font.size * 1.32)
        wrapped = [theme.wrap(bullet, font, max_text_w) for bullet in bullets]
        trimmed, heights = [], []
        for lines in wrapped:
            if len(lines) > 3:
                lines = lines[:3]
                lines[-1] = lines[-1].rstrip(" .,;:") + "…"
            trimmed.append(lines)
            heights.append(line_h * len(lines) + pad_y * 2)
        gap = theme.px(18 if theme.vertical else 14)
        total = sum(heights) + gap * max(0, len(bullets) - 1)
        if total > available:
            break
        layout = (font, line_h, trimmed, heights, gap, total)
    if layout is None:
        font = theme.sans(22)
        line_h = int(font.size * 1.32)
        trimmed = [theme.wrap(bullet, font, max_text_w)[:3] for bullet in bullets]
        heights = [line_h * len(lines) + pad_y * 2 for lines in trimmed]
        gap = theme.px(12)
        layout = (font, line_h, trimmed, heights, gap, sum(heights))

    text_font, line_h, wrapped, heights, gap, total = layout
    top = block_top + max(0.0, (available - total) * (0.34 if theme.vertical else 0.5))
    rule_w = int(width * 0.18 * mot.spring(clamp01((t - 0.1) / 0.5), damping=5, frequency=7))
    draw.rounded_rectangle([x0, block_top - theme.px(18), x0 + max(2, rule_w),
                            block_top - theme.px(14)], radius=2,
                           fill=rgba(theme.palette.accent, 220))

    num_font = theme.mono_bold(int(text_font.size * 0.56))
    cursor = top
    for index, bullet in enumerate(bullets):
        appear = _stagger(t, index, len(bullets), spread=style.stagger)
        card_h = heights[index]
        if appear <= 0:
            cursor += card_h + gap
            continue
        ease = mot.spring(appear, damping=6.0, frequency=8.5)
        slide = int((1 - ease) * theme.px(64))
        alpha = clamp01(appear * 1.7)
        card = (x0 + slide, cursor, x1, cursor + card_h)
        draw.rounded_rectangle(card, radius=theme.px(16),
                               fill=rgba(theme.palette.panel_alt, int(225 * alpha)),
                               outline=rgba(theme.palette.edge, int(200 * alpha)), width=1)
        bar_w = max(2, int(theme.px(5) * clamp01(appear * 1.4)))
        draw.rounded_rectangle(
            [card[0], cursor + theme.px(10), card[0] + bar_w, cursor + card_h - theme.px(10)],
            radius=2, fill=rgba(theme.palette.accent, int(235 * alpha)),
        )
        cy = cursor + card_h / 2
        badge_x = x0 + slide + pad_x + badge_r
        r = badge_r * (0.7 + 0.3 * ease)
        draw.ellipse(
            [badge_x - r, cy - r, badge_x + r, cy + r],
            fill=rgba("#0A1219", int(255 * alpha)),
            outline=rgba(theme.palette.accent, int(220 * alpha)),
            width=max(1, theme.px(1.6)),
        )
        text_center(draw, (badge_x, cy), str(index + 1), num_font,
                    theme.palette.accent, int(255 * alpha))
        mot.pulse_ring(draw, (badge_x, cy), r, (appear - 0.25) / 0.75, theme.palette.accent)

        text_y = cursor + pad_y
        for line_index, line in enumerate(wrapped[index]):
            draw.text(
                (text_x + slide, text_y + line_index * line_h), line, font=text_font,
                fill=rgba(theme.palette.text_soft, int(255 * alpha)),
            )
        mot.shine(layer, (int(card[0]), int(cursor), int(card[2]), int(cursor + card_h)),
                  (appear - 0.35) / 0.5, alpha=13, width=0.16)
        cursor += card_h + gap

    canvas.alpha_composite(layer)
    return canvas


# ---------------------------------------------------------------------- stat
_COUNT_RE = __import__("re").compile(r"^([^\d+\-]*)(-?\d+(?:\.\d+)?)(.*)$")


def _count_up(value: str, progress: float) -> str:
    """Numbers tick up as the card lands; anything else is shown as written."""
    match = _COUNT_RE.match(value.strip())
    if not match:
        return value
    prefix, number, suffix = match.groups()
    decimals = len(number.split(".")[1]) if "." in number else 0
    target = float(number)
    current = target * mot.out_quint(progress)
    shown = f"{current:.{decimals}f}" if decimals else f"{int(round(current))}"
    return f"{prefix}{shown}{suffix}"


def render_stat(frame: Frame, t: float, clock: float, canvas: Image.Image) -> Image.Image:
    theme = frame.theme
    style = theme.style
    x0, y0, x1, y1 = frame.content
    width, height = x1 - x0, y1 - y0
    layer, draw = new_layer(canvas.size)

    heading = frame.scene.heading or ""
    if heading:
        head_font, head_lines = theme.fit_heading(heading, width, max_lines=2, start=52, minimum=32)
        head_line_h = int(head_font.size * 1.3)
        word_total = sum(len(line.split(" ")) for line in head_lines)
        first = 0
        for index, line in enumerate(head_lines):
            mot.kinetic_line(layer, (x0, y0 + index * head_line_h), line, head_font,
                             theme.palette.text, t, first, word_total, spread=0.28,
                             rise=style.rise, overshoot=style.spring,
                             accent=theme.palette.accent)
            first += len(line.split(" "))
        y0 += head_line_h * len(head_lines) + theme.px(20)

    stats = frame.scene.stats[:3]
    if not stats:
        canvas.alpha_composite(layer)
        return canvas

    stacked = theme.vertical or len(stats) == 1
    gap = theme.px(18)
    if stacked:
        row_h = (y1 - y0 - gap * (len(stats) - 1)) / max(1, len(stats))
        boxes = [(x0, y0 + index * (row_h + gap), x1, y0 + index * (row_h + gap) + row_h)
                 for index in range(len(stats))]
    else:
        col_w = (width - gap * (len(stats) - 1)) / max(1, len(stats))
        boxes = [(x0 + index * (col_w + gap), y0, x0 + index * (col_w + gap) + col_w, y1)
                 for index in range(len(stats))]

    for index, stat in enumerate(stats):
        appear = _stagger(t, index, len(stats), spread=0.34)
        if appear <= 0:
            continue
        ease = mot.spring(appear, damping=5.5, frequency=8.0)
        bx0, by0, bx1, by1 = boxes[index]
        bw, bh = bx1 - bx0, by1 - by0
        pad = theme.px(26 if not theme.vertical else 22)
        inner_w = bw - pad * 2
        alpha = clamp01(appear * 1.6)

        value = _count_up(stat.value, appear)
        size = 150 if theme.vertical else 128
        value_font = theme.bold(size)
        while size > 44 and draw.textlength(value, font=value_font) > inner_w * 0.94:
            size -= 6
            value_font = theme.bold(size)
        if draw.textlength(value, font=value_font) > inner_w:
            value = fit_text(draw, value, value_font, inner_w)

        label_font = theme.semibold(32 if theme.vertical else 34)
        while label_font.size > 20 and len(theme.wrap(stat.label, label_font, inner_w * 0.96)) > 2:
            label_font = theme.semibold(label_font.size - 2)
        label_lines = theme.wrap(stat.label, label_font, inner_w * 0.96)[:2]

        note_lines: list[str] = []
        note_font = theme.sans(22 if theme.vertical else 24)
        if stat.note:
            while note_font.size > 14 and len(theme.wrap(stat.note, note_font, inner_w)) > 2:
                note_font = theme.sans(note_font.size - 1)
            note_lines = theme.wrap(stat.note, note_font, inner_w)[:2]

        value_h = int(value_font.size * 1.02)
        label_h = int(label_font.size * 1.28)
        note_h = int(note_font.size * 1.32)
        meter_h = theme.px(6)
        block = value_h + theme.px(14) + meter_h + theme.px(18) + label_h * len(label_lines)
        if note_lines:
            block += theme.px(8) + note_h * len(note_lines)

        card_h = min(bh, block + pad * 2)
        card_top = by0 + (bh - card_h) * (0.5 if len(stats) == 1 else 0.34)
        slide = int((1 - ease) * theme.px(46))
        card = (bx0 + slide, card_top, bx1 + slide, card_top + card_h)
        draw.rounded_rectangle(card, radius=theme.px(20),
                               fill=rgba(theme.palette.panel_alt, int(232 * alpha)),
                               outline=rgba(theme.palette.edge, int(210 * alpha)), width=1)
        draw.rounded_rectangle([card[0], card[1], card[0] + max(2, theme.px(5)), card[3]],
                               radius=2, fill=rgba(theme.palette.accent, int(240 * alpha)))

        cx = (card[0] + card[2]) / 2
        row = card_top + pad
        scale = 0.82 + 0.18 * ease
        text_center(draw, (cx, row + value_h / 2 - int((1 - scale) * 24)), value, value_font,
                    theme.palette.accent, int(255 * alpha))
        row += value_h + theme.px(14)

        meter_w = int(inner_w * 0.62 * mot.spring(clamp01((appear - 0.1) / 0.7), damping=5, frequency=7))
        meter_left = cx - meter_w / 2
        draw.rounded_rectangle([meter_left, row, meter_left + max(2, meter_w), row + meter_h],
                               radius=3, fill=rgba(theme.palette.accent, int(230 * alpha)))
        draw.rounded_rectangle([meter_left, row, card[2] - pad, row + max(1, meter_h // 2)],
                               radius=2, fill=rgba(theme.palette.edge, int(160 * alpha)))
        row += meter_h + theme.px(18)

        for line in label_lines:
            text_center(draw, (cx, row + label_h / 2), line, label_font,
                        theme.palette.text_soft, int(255 * alpha))
            row += label_h
        row += theme.px(8)
        for line in note_lines:
            text_center(draw, (cx, row + note_h / 2), line, note_font,
                        theme.palette.muted, int(230 * alpha))
            row += note_h

        mot.shine(layer, (int(card[0]), int(card[1]), int(card[2]), int(card[3])),
                  (appear - 0.3) / 0.5, alpha=30)
        mot.pulse_ring(draw, (card[0] + theme.px(18), card[1] + theme.px(18)),
                       theme.px(8), (appear - 0.15) / 0.7, theme.palette.accent)

    canvas.alpha_composite(layer)
    return canvas


# ------------------------------------------------------------------- diagram
_NODE_STYLES = {
    "client": ("#34D399", "monitor"),
    "user": ("#34D399", "user"),
    "service": ("#22D3EE", "box"),
    "api": ("#22D3EE", "braces"),
    "gateway": ("#22D3EE", "hex"),
    "db": ("#A78BFA", "cylinder"),
    "cache": ("#A78BFA", "stack"),
    "queue": ("#FBBF24", "queue"),
    "cloud": ("#8A9AAC", "cloud"),
    "file": ("#8A9AAC", "file"),
}


def _levels(nodes: Sequence[DiagramNode], edges: Sequence[DiagramEdge]) -> dict[str, int]:
    ids = [n.id for n in nodes]
    level = {node_id: 0 for node_id in ids}
    incoming = {node_id: 0 for node_id in ids}
    outgoing: dict[str, list[str]] = {node_id: [] for node_id in ids}
    for edge in edges:
        if edge.source in level and edge.target in level:
            outgoing[edge.source].append(edge.target)
            incoming[edge.target] += 1
    queue = [node_id for node_id in ids if incoming[node_id] == 0]
    if not queue:
        queue = [ids[0]]
    visited: set[str] = set()
    while queue:
        node_id = queue.pop(0)
        if node_id in visited:
            continue
        visited.add(node_id)
        for target in outgoing[node_id]:
            level[target] = max(level[target], level[node_id] + 1)
            incoming[target] -= 1
            if incoming[target] <= 0:
                queue.append(target)
    for node_id in ids:
        if node_id not in visited:
            level[node_id] = 0
    # Compact levels so they start at 0 even after cycles were broken.
    used = sorted(set(level.values()))
    remap = {value: index for index, value in enumerate(used)}
    return {node_id: remap[value] for node_id, value in level.items()}


def _draw_node_icon(draw: ImageDraw.ImageDraw, kind: str, center: tuple[float, float], size: float,
                    color: str, alpha: int) -> None:
    cx, cy = center
    half = size / 2
    stroke = max(1, int(size * 0.09))
    if kind == "cylinder":
        draw.ellipse([cx - half, cy - half, cx + half, cy - half * 0.35], outline=rgba(color, alpha), width=stroke)
        draw.line([(cx - half, cy - half * 0.65), (cx - half, cy + half * 0.55)], fill=rgba(color, alpha), width=stroke)
        draw.line([(cx + half, cy - half * 0.65), (cx + half, cy + half * 0.55)], fill=rgba(color, alpha), width=stroke)
        draw.arc([cx - half, cy + half * 0.25, cx + half, cy + half * 1.05], 0, 180, fill=rgba(color, alpha), width=stroke)
    elif kind == "queue":
        for i in range(3):
            y = cy - half * 0.6 + i * half * 0.6
            draw.rounded_rectangle([cx - half, y, cx + half, y + half * 0.3], radius=2, outline=rgba(color, alpha), width=stroke)
    elif kind == "stack":
        for i in range(3):
            y = cy + half * 0.5 - i * half * 0.45
            draw.ellipse([cx - half, y - half * 0.18, cx + half, y + half * 0.18], outline=rgba(color, alpha), width=stroke)
    elif kind == "cloud":
        draw.arc([cx - half, cy - half * 0.6, cx, cy + half * 0.5], 90, 300, fill=rgba(color, alpha), width=stroke)
        draw.arc([cx - half * 0.2, cy - half * 0.9, cx + half, cy + half * 0.3], 180, 20, fill=rgba(color, alpha), width=stroke)
        draw.line([(cx - half * 0.85, cy + half * 0.5), (cx + half * 0.8, cy + half * 0.5)], fill=rgba(color, alpha), width=stroke)
    elif kind == "braces":
        font_size = int(size * 0.9)
        from PIL import ImageFont

        try:
            font = ImageFont.truetype(theme_font_path(), font_size)
        except Exception:
            return
        text_center(draw, (cx, cy), "{}", font, color, alpha)
    elif kind == "hex":
        points = [(cx + half * math.cos(math.radians(60 * i - 30)), cy + half * math.sin(math.radians(60 * i - 30))) for i in range(6)]
        draw.polygon(points, outline=rgba(color, alpha), width=stroke)
    elif kind == "monitor":
        draw.rounded_rectangle([cx - half, cy - half * 0.8, cx + half, cy + half * 0.4], radius=3, outline=rgba(color, alpha), width=stroke)
        draw.line([(cx, cy + half * 0.4), (cx, cy + half * 0.75)], fill=rgba(color, alpha), width=stroke)
        draw.line([(cx - half * 0.5, cy + half * 0.8), (cx + half * 0.5, cy + half * 0.8)], fill=rgba(color, alpha), width=stroke)
    elif kind == "user":
        draw.ellipse([cx - half * 0.4, cy - half * 0.85, cx + half * 0.4, cy - half * 0.05], outline=rgba(color, alpha), width=stroke)
        draw.arc([cx - half * 0.8, cy - half * 0.1, cx + half * 0.8, cy + half * 1.2], 200, 340, fill=rgba(color, alpha), width=stroke)
    elif kind == "file":
        draw.polygon(
            [(cx - half * 0.7, cy - half), (cx + half * 0.25, cy - half), (cx + half * 0.7, cy - half * 0.5),
             (cx + half * 0.7, cy + half), (cx - half * 0.7, cy + half)],
            outline=rgba(color, alpha), width=stroke,
        )
        draw.line([(cx - half * 0.35, cy), (cx + half * 0.35, cy)], fill=rgba(color, alpha), width=stroke)
    else:
        draw.rounded_rectangle([cx - half, cy - half, cx + half, cy + half], radius=4, outline=rgba(color, alpha), width=stroke)
        draw.ellipse([cx - stroke, cy - stroke, cx + stroke, cy + stroke], fill=rgba(color, alpha))


def theme_font_path() -> str:
    return "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def _fit_node_text(theme: Theme, node, max_w: float, max_h: float, ts: float,
                   size: int | None = None):
    """Shrink a node label until it fits the box, then truncate with an ellipsis."""
    size = int((23 if theme.vertical else 26) * ts) if size is None else size
    while True:
        font = theme.semibold(max(10, size))
        lines = theme.wrap(node.label, font, max_w)
        if len(lines) > 3:
            lines = lines[:3]
            lines[-1] = lines[-1].rstrip(" .,;:") + "…"
        line_h = int(font.size * 1.25)
        note_font = theme.mono(max(9, int(font.size * 0.55)))
        note_line_h = int(note_font.size * 1.35)
        notes: list[str] = []
        if node.note:
            room = max_h - line_h * len(lines) - theme.px(4)
            if room >= note_line_h:
                notes = theme.wrap(node.note, note_font, max_w)[: max(1, int(room // note_line_h))]
                if len(theme.wrap(node.note, note_font, max_w)) > len(notes):
                    notes[-1] = notes[-1].rstrip(" .,;:") + "…"
        block = line_h * len(lines) + (note_line_h * len(notes) + theme.px(4) if notes else 0)
        if block <= max_h or size <= 10:
            return lines, font, notes, note_font, line_h, note_line_h, size
        size -= 2


def _draw_node(canvas: Image.Image, theme: Theme, node, box: tuple[float, float, float, float],
               *, color: str, icon: str, alpha: int, ts: float, size: int | None = None,
               scale: float = 1.0) -> None:
    """Draw one diagram node. Everything is clipped to the rounded box."""
    bx0, by0, bx1, by1 = (int(round(value)) for value in box)
    width, height = max(2, bx1 - bx0), max(2, by1 - by0)
    radius = theme.px(12)
    pad = max(6, int(theme.px(18)))

    icon_size = min(theme.px(34), height * 0.5)
    text_x = pad + icon_size + theme.px(14)
    text_w = width - text_x - pad
    show_icon = text_w >= theme.px(56)
    if not show_icon:
        text_x, text_w = pad, width - pad * 2

    lines, font, notes, note_font, line_h, note_h, _ = _fit_node_text(
        theme, node, max(1.0, text_w), max(1.0, height - pad * 1.2), ts, size
    )

    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    draw.rounded_rectangle(
        [0, 0, width - 1, height - 1],
        radius=radius,
        fill=rgba("#0D1621", alpha),
        outline=rgba(blend("#0D1621", color, 0.45), alpha),
        width=max(1, theme.px(1.3)),
    )
    if show_icon:
        _draw_node_icon(draw, icon, (pad + icon_size / 2, height / 2), icon_size, color, alpha)

    block_h = line_h * len(lines) + (note_h * len(notes) + theme.px(4) if notes else 0)
    y = (height - block_h) / 2
    for row in lines:
        draw.text((text_x, y), row, font=font, fill=rgba(theme.palette.text, alpha))
        y += line_h
    if notes:
        y += theme.px(4)
        for row in notes:
            draw.text((text_x, y), row, font=note_font, fill=rgba(theme.palette.muted, alpha))
            y += note_h

    mask = Image.new("L", (width, height), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, width - 1, height - 1], radius=radius, fill=255)
    layer.putalpha(ImageChops.multiply(layer.getchannel("A"), mask))
    if abs(scale - 1.0) > 0.002:
        scaled = layer.resize((max(1, int(width * scale)), max(1, int(height * scale))),
                              Image.BICUBIC)
        canvas.alpha_composite(scaled, (bx0 - (scaled.width - width) // 2,
                                        by0 - (scaled.height - height) // 2))
    else:
        canvas.alpha_composite(layer, (bx0, by0))


def render_diagram(frame: Frame, t: float, clock: float, canvas: Image.Image) -> Image.Image:
    theme = frame.theme
    scene = frame.scene
    diagram = scene.diagram
    if diagram is None:
        return canvas
    x0, y0, x1, y1 = frame.content
    width, height = x1 - x0, y1 - y0
    layer, draw = new_layer(canvas.size)

    nodes = diagram.nodes
    edges = diagram.edges
    levels = _levels(nodes, edges)
    level_count = max(levels.values()) + 1
    direction = diagram.direction
    if theme.vertical and direction == "lr" and level_count > 2:
        direction = "tb"
    if not theme.vertical and direction == "tb" and level_count > 4:
        direction = "lr"

    by_level: dict[int, list[DiagramNode]] = {}
    for node in nodes:
        by_level.setdefault(levels[node.id], []).append(node)

    heading = scene.heading or ""
    head_h = 0
    head_font = None
    head_lines: list[str] = []
    if heading:
        head_font, head_lines = theme.fit_heading(heading, width, max_lines=1, start=40, minimum=28)
        head_h = int(head_font.size * 1.5)

    area = (x0, y0 + head_h, x1, y1)
    aw, ah = area[2] - area[0], area[3] - area[1]
    max_per_level = max(len(v) for v in by_level.values())
    ts = _type_scale(theme)
    gap_x = int(theme.px(104) * ts)
    gap_y = int(theme.px(64) * ts)
    if direction == "lr":
        node_w = min(theme.px(272) * ts, (aw - gap_x * (level_count - 1)) / level_count)
        node_h = min(theme.px(104) * ts, (ah - gap_y * (max_per_level - 1)) / max_per_level)
        span_x = level_count * node_w + (level_count - 1) * gap_x
        span_y = max_per_level * node_h + (max_per_level - 1) * gap_y
    else:
        node_h = min(theme.px(140) * ts, (ah - theme.px(76) * ts * (level_count - 1)) / level_count)
        node_w = min(theme.px(280) * ts, (aw - gap_x * (max_per_level - 1)) / max_per_level)
        gap_y = max(theme.px(58) * ts,
                    min(theme.px(150) * ts, (ah - node_h * level_count) / max(1, level_count - 1)))
        span_x = max_per_level * node_w + (max_per_level - 1) * gap_x
        span_y = level_count * node_h + (level_count - 1) * gap_y

    if heading and head_font is not None:
        mot.kinetic_line(layer, (x0, y0 + theme.px(6)), head_lines[0], head_font,
                         theme.palette.text, t, 0, len(head_lines[0].split(" ")),
                         spread=0.26, rise=theme.style.rise, overshoot=theme.style.spring,
                         accent=theme.palette.accent)

    pos: dict[str, tuple[float, float, float, float]] = {}
    for level, group in by_level.items():
        count = len(group)
        if direction == "lr":
            cx = area[0] + (aw - span_x) / 2 + (node_w + gap_x) * level + node_w / 2
            span = node_h * count + gap_y * (count - 1)
            start = area[1] + (ah - span) / 2 + node_h / 2
            for i, node in enumerate(group):
                cy = start + i * (node_h + gap_y)
                pos[node.id] = (cx - node_w / 2, cy - node_h / 2, cx + node_w / 2, cy + node_h / 2)
        else:
            cy = area[1] + (ah - span_y) / 2 + (node_h + gap_y) * level + node_h / 2
            span = node_w * count + gap_x * (count - 1)
            start = area[0] + (aw - span) / 2 + node_w / 2
            for i, node in enumerate(group):
                cx = start + i * (node_w + gap_x)
                pos[node.id] = (cx - node_w / 2, cy - node_h / 2, cx + node_w / 2, cy + node_h / 2)

    # Edges first so boxes sit on top.
    edge_alpha_base = clamp01((t - 0.25) / 0.45)
    for i, edge in enumerate(edges):
        if edge.source not in pos or edge.target not in pos:
            continue
        sx0, sy0, sx1, sy1 = pos[edge.source]
        tx0, ty0, tx1, ty1 = pos[edge.target]
        if direction == "lr":
            p0 = (sx1, (sy0 + sy1) / 2)
            p3 = (tx0, (ty0 + ty1) / 2)
            dx = max(theme.px(24), (p3[0] - p0[0]) * 0.45)
            p1 = (p0[0] + dx, p0[1])
            p2 = (p3[0] - dx, p3[1])
        else:
            p0 = ((sx0 + sx1) / 2, sy1)
            p3 = ((tx0 + tx1) / 2, ty0)
            dy = max(theme.px(22), (p3[1] - p0[1]) * 0.45)
            p1 = (p0[0], p0[1] + dy)
            p2 = (p3[0], p3[1] - dy)
        progress = clamp01((t - 0.2 - 0.03 * i) / 0.35)
        alpha = int(210 * min(edge_alpha_base, progress if progress > 0 else 0))
        if alpha <= 0:
            continue
        points = bezier_points(p0, p1, p2, p3, steps=36, progress=progress)
        if len(points) >= 2:
            draw.line(points, fill=rgba(theme.palette.dim, alpha), width=max(1, theme.px(1.6)), joint="curve")
            angle = math.atan2(points[-1][1] - points[-2][1], points[-1][0] - points[-2][0])
            arrow_head(draw, points[-1], angle, theme.px(9), theme.palette.muted, alpha)
        if edge.label and progress > 0.6:
            mid = bezier(p0, p1, p2, p3, 0.5)
            font = theme.mono(int(12 * ts))
            span = abs(p3[0] - p0[0]) if direction == "lr" else abs(p3[1] - p0[1])
            room = max(6, int(span / max(1.0, font.size * 0.62)))
            if direction != "lr":
                room = max(room, 20)
            label = shorten(edge.label, min(room, 28))
            lw = draw.textlength(label, font=font)
            if direction == "lr":
                lx = min(max(mid[0], area[0] + lw / 2 + 6), area[2] - lw / 2 - 6)
                ly = mid[1] - theme.px(22)
            else:
                lx = min(max(mid[0] + theme.px(20) + lw / 2, area[0] + lw / 2 + 6), area[2] - lw / 2 - 6)
                ly = mid[1]
            draw.rounded_rectangle(
                [lx - lw / 2 - 6, ly - 8, lx + lw / 2 + 6, ly + 8],
                radius=8,
                fill=rgba("#080E15", 245),
                outline=rgba(theme.palette.edge, 255),
            )
            draw.text((lx - lw / 2, ly - font.size * 0.55), label, font=font,
                      fill=rgba(theme.palette.text_soft, 235))
        if t > 0.75 and progress >= 1:
            packet = (clock * 0.4 + i * 0.23) % 1.0
            px, py = bezier(p0, p1, p2, p3, packet)
            r = theme.px(3.2)
            draw.ellipse([px - r, py - r, px + r, py + r], fill=rgba(theme.palette.accent, 210))

    label_size = min(
        _fit_node_text(theme, node, node_w - theme.px(70), node_h - theme.px(20), ts)[6]
        for node in nodes
    )
    for i, node in enumerate(nodes):
        if node.id not in pos:
            continue
        appear = clamp01((t - 0.03 * i) / 0.34)
        if appear <= 0:
            continue
        bx0, by0, bx1, by1 = pos[node.id]
        color, icon = _NODE_STYLES.get(node.kind, ("#22D3EE", "box"))
        ease = mot.spring(appear, damping=5.5, frequency=9.0)
        _draw_node(canvas, theme, node, (bx0, by0, bx1, by1),
                   color=color, icon=icon, alpha=int(255 * clamp01(appear * 1.5)),
                   ts=ts, size=label_size, scale=0.84 + 0.16 * ease)
        mot.pulse_ring(draw, ((bx0 + bx1) / 2, (by0 + by1) / 2), (bx1 - bx0) * 0.42,
                       (appear - 0.2) / 0.7, color)

    canvas.alpha_composite(layer)
    return canvas


# ----------------------------------------------------------------------- api
_STATUS_COLORS = {
    200: "#34D399", 201: "#34D399", 202: "#34D399", 204: "#34D399",
    301: "#FBBF24", 302: "#FBBF24", 304: "#FBBF24",
    400: "#FBBF24", 401: "#F87171", 403: "#F87171", 404: "#F87171",
    422: "#FBBF24", 500: "#F87171", 502: "#F87171", 503: "#F87171",
}


def render_api(frame: Frame, t: float, clock: float, canvas: Image.Image) -> Image.Image:
    theme = frame.theme
    api = frame.scene.api
    if api is None:
        return canvas
    cx0, cy0, cx1, cy1 = frame.content
    content_w, content_h = cx1 - cx0, cy1 - cy0
    layer, draw = new_layer(canvas.size)

    heading = frame.scene.heading or ""
    head_font = None
    head_h = 0
    if heading:
        head_font, head_lines = theme.fit_heading(heading, content_w, max_lines=1, start=38, minimum=26)
        head_h = int(head_font.size * 1.5)

    ts = _type_scale(theme)
    small = theme.mono(int(16 * ts))
    body_font = theme.mono(int(18 * ts))
    body_line_h = int(theme.px(22) * ts)
    req_body = pretty_json(api.body, max_lines=10) if api.body is not None else []
    headers = list(api.headers.items())[:4]
    res_body = pretty_json(api.response_body, max_lines=14)
    req_lines = len(headers) + len(req_body) + (1 if req_body else 0)
    res_lines = len(res_body)

    chrome = int((theme.px(46) + theme.px(16) + theme.px(34) + theme.px(12) + theme.px(16)) * ts)
    needed_req = chrome + req_lines * body_line_h
    needed_res = chrome + res_lines * body_line_h
    gap = theme.px(20)
    vertical = theme.vertical

    head_gap = theme.px(16) if heading else 0
    if vertical:
        total = needed_req + needed_res + gap
        box_h = min(content_h - head_h - head_gap, total)
        req_h = int((box_h - gap) * (needed_req / max(1, needed_req + needed_res)))
        req_h = max(needed_req, min(req_h, box_h - gap - theme.px(120)))
        res_h = box_h - gap - req_h
        block_top = cy0 + (content_h - head_h - head_gap - box_h) // 2
        top = block_top + head_h + head_gap
        panels = [
            (cx0, top, cx1, top + req_h),
            (cx0, top + req_h + gap, cx1, top + box_h),
        ]
    else:
        box_h = min(content_h - head_h - head_gap, max(needed_req, needed_res))
        block_top = cy0 + (content_h - head_h - head_gap - box_h) // 2
        top = block_top + head_h + head_gap
        req_w = int((content_w - gap) * 0.44)
        panels = [
            (cx0, top, cx0 + req_w, top + box_h),
            (cx0 + req_w + gap, top, cx1, top + box_h),
        ]

    if heading and head_font is not None:
        mot.kinetic_line(layer, (cx0, block_top + theme.px(2)), head_lines[0], head_font,
                         theme.palette.text, t, 0, len(head_lines[0].split(" ")),
                         spread=0.24, rise=theme.style.rise * 0.7,
                         overshoot=theme.style.spring, accent=theme.palette.accent)

    def panel(box, title, accent, appear, subtitle=None):
        bx0, by0, bx1, by1 = box
        alpha = int(255 * appear)
        draw.rounded_rectangle(
            [bx0, by0, bx1, by1], radius=theme.px(14),
            fill=rgba("#0B131C", alpha), outline=rgba(theme.palette.edge, alpha), width=1,
        )
        draw.rounded_rectangle(
            [bx0, by0, bx0 + theme.px(4), by0 + theme.px(34)], radius=2, fill=rgba(accent, alpha)
        )
        font = theme.mono(int(16 * ts))
        theme.tracked(draw, (bx0 + theme.px(18), by0 + theme.px(13)), title, font, theme.palette.muted, 0.16)
        if subtitle:
            w = draw.textlength(subtitle, font=font)
            draw.text((bx1 - theme.px(18) - w, by0 + theme.px(13)), subtitle, font=font,
                      fill=rgba(theme.palette.dim, alpha))
        mot.shine(layer, (int(bx0), int(by0), int(bx1), int(by1)), (appear - 0.4) / 0.5, alpha=22)
        return (bx0 + theme.px(20), by0 + int(theme.px(48) * ts),
                bx1 - theme.px(20), by1 - theme.px(16))

    # Request
    appear_req = mot.spring(clamp01(t / 0.4), damping=6.0, frequency=8.5)
    panels[0] = (panels[0][0] - int((1 - appear_req) * theme.px(52)), panels[0][1],
                 panels[0][2] - int((1 - appear_req) * theme.px(52)), panels[0][3])
    rx0, ry0, rx1, ry1 = panel(panels[0], "REQUEST", theme.palette.accent, appear_req, api.method)
    method_font = theme.mono_bold(int(18 * ts))
    method_w, method_h = pill(
        draw, (rx0, ry0), api.method, method_font,
        "#04121A", theme.palette.accent, pad_x=int(theme.px(11) * ts), pad_y=int(theme.px(5) * ts),
        alpha=int(255 * appear_req),
    )
    url_font = theme.mono(int(21 * ts))
    url = fit_text(draw, api.path, url_font, rx1 - (rx0 + method_w + theme.px(12)))
    draw.text(
        (rx0 + method_w + theme.px(12), ry0 + theme.px(6)),
        url, font=url_font, fill=rgba(theme.palette.text, int(255 * appear_req)),
    )
    cursor_y = ry0 + method_h + theme.px(14)
    for key, value in headers:
        if cursor_y > ry1 - body_line_h:
            break
        draw.text((rx0, cursor_y), fit_text(draw, f"{key}: {value}", small, rx1 - rx0), font=small,
                  fill=rgba(theme.palette.muted, int(255 * appear_req)))
        cursor_y += body_line_h
    if req_body:
        cursor_y += theme.px(8)
        for line in req_body:
            if cursor_y > ry1 - body_line_h:
                break
            draw.text((rx0, cursor_y), fit_text(draw, line, body_font, rx1 - rx0), font=body_font,
                      fill=rgba(theme.palette.str_, int(255 * appear_req)))
            cursor_y += body_line_h

    if 0.3 < t < 0.6:
        mid_x = (panels[0][2] + panels[1][0]) / 2 if not vertical else (cx0 + cx1) / 2
        mid_y = (panels[0][3] + panels[1][1]) / 2 if vertical else (panels[0][1] + panels[0][3]) / 2
        blink = 0.55 + 0.45 * math.sin(clock * 12)
        r = theme.px(7)
        draw.ellipse([mid_x - r, mid_y - r, mid_x + r, mid_y + r], fill=rgba(theme.palette.accent, int(220 * blink)))

    # Response
    appear_res = mot.spring(clamp01((t - 0.4) / 0.42), damping=6.0, frequency=8.5)
    if appear_res > 0:
        panels[1] = (panels[1][0] + int((1 - appear_res) * theme.px(52)), panels[1][1],
                     panels[1][2] + int((1 - appear_res) * theme.px(52)), panels[1][3])
        status = api.response_status or 200
        color = _STATUS_COLORS.get(status, "#34D399" if status < 400 else "#F87171")
        px0, py0, px1, py1 = panel(panels[1], "RESPONSE", color, appear_res)
        status_font = theme.mono_bold(int(18 * ts))
        status_w, _ = pill(draw, (px0, py0), str(status), status_font, "#04121A", color,
                           pad_x=int(theme.px(11) * ts), pad_y=int(theme.px(5) * ts),
                           alpha=int(255 * appear_res))
        meta = []
        if api.latency_ms:
            meta.append(f"{api.latency_ms} ms")
        meta.append("application/json")
        draw.text((px0 + status_w + theme.px(14), py0 + int(theme.px(7) * ts)), " · ".join(meta), font=small,
                  fill=rgba(theme.palette.muted, int(255 * appear_res)))
        from ..highlight import highlight_lines

        line_y = py0 + int(theme.px(42) * ts)
        rendered = highlight_lines("\n".join(res_body), "json")
        for tokens in rendered:
            if line_y > py1 - body_line_h:
                break
            x = px0
            for chunk, hex_color in tokens:
                draw.text((x, line_y), chunk, font=body_font, fill=rgba(hex_color, int(255 * appear_res)))
                x += draw.textlength(chunk, font=body_font)
            line_y += body_line_h

    canvas.alpha_composite(layer)
    return canvas


# ------------------------------------------------------------------- browser
def _browser_block_height(theme: Theme, block, page_w: float, body_font, code_font, u) -> int:
    if block.type == "heading":
        return u(52)
    if block.type == "text":
        lines = theme.wrap(block.text or "", body_font, page_w)[:4]
        return int(len(lines) * u(38) + u(10))
    if block.type == "list":
        height = 0
        for item in [entry for entry in block.items[:4] if entry.strip()]:
            height += u(38) * min(2, max(1, len(theme.wrap(item, body_font, page_w - u(26)))))
        return height + u(8)
    if block.type == "code":
        lines = [row for row in (block.text or "").split("\n") if row.strip()][:6]
        return u(28) + len(lines) * u(26) + u(14) if lines else 0
    if block.type == "table":
        return min(5, len(block.rows)) * u(34) + u(10)
    if block.type == "badge":
        return u(36)
    if block.type == "input":
        return u(56)
    return 0


def render_browser(frame: Frame, t: float, clock: float, canvas: Image.Image) -> Image.Image:
    theme = frame.theme
    browser = frame.scene.browser
    if browser is None:
        return canvas
    cx0, cy0, cx1, cy1 = frame.content
    content_w, content_h = cx1 - cx0, cy1 - cy0
    layer, draw = new_layer(canvas.size)
    ts = _type_scale(theme)

    def u(value: float) -> int:
        return int(theme.px(value) * ts)

    radius = u(14)
    bar_h = u(44)
    page_pad = u(24)
    page_w = content_w - page_pad * 2
    body_font = theme.sans(int(26 * ts))
    heading_font = theme.semibold(int(42 * ts))
    code_font = theme.mono(int(18 * ts))
    small = theme.mono(int(15 * ts))

    blocks = browser.blocks[:8] or [
        BrowserBlock(type="heading", text=frame.scene.heading or browser.title or "Live demo")
    ]
    page_h = sum(_browser_block_height(theme, b, page_w, body_font, code_font, u) for b in blocks)
    needed = bar_h + page_pad * 2 + page_h
    x0, y0, x1, y1 = frame.window_box(needed, min_ratio=0.3)
    enter = mot.spring(clamp01(t / 0.45), damping=6.0, frequency=8.5)
    drop = int((1 - enter) * theme.px(56))
    y0 += drop
    y1 += drop
    win_w, win_h = x1 - x0, y1 - y0

    draw.rounded_rectangle(
        [x0, y0, x1, y1], radius=radius, fill=rgba("#0B1219", 255),
        outline=rgba(theme.palette.edge, 255), width=1,
    )
    draw.rounded_rectangle([x0, y0, x1, y0 + bar_h + radius], radius=radius, fill=rgba("#111B26", 255))
    draw.rectangle([x0, y0 + bar_h, x1, y0 + bar_h + radius], fill=rgba("#111B26", 255))
    draw.line([(x0, y0 + bar_h), (x1, y0 + bar_h)], fill=rgba(theme.palette.edge_soft, 255), width=1)
    for i, color in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
        cx = x0 + theme.px(20) + i * theme.px(17)
        r = theme.px(4.6)
        draw.ellipse([cx - r, y0 + bar_h / 2 - r, cx + r, y0 + bar_h / 2 + r], fill=rgba(color, 255))

    url_font = theme.mono(int(17 * ts))
    url = fit_text(draw, browser.url, url_font, max(theme.px(40), win_w - theme.px(120)))
    url_w = draw.textlength(url, font=url_font)
    pill_w = min(win_w - theme.px(200), url_w + theme.px(52))
    pill_x = x0 + (win_w - pill_w) / 2
    draw.rounded_rectangle(
        [pill_x, y0 + theme.px(11), pill_x + pill_w, y0 + bar_h - theme.px(11)],
        radius=theme.px(8), fill=rgba("#0A121A", 255), outline=rgba(theme.palette.edge_soft, 255),
    )
    lock_x = pill_x + theme.px(14)
    lock_cy = y0 + bar_h / 2
    draw.rounded_rectangle(
        [lock_x, lock_cy - theme.px(2), lock_x + theme.px(9), lock_cy + theme.px(7)],
        radius=2, outline=rgba(theme.palette.accent3, 220), width=1,
    )
    draw.arc(
        [lock_x + theme.px(1), lock_cy - theme.px(8), lock_x + theme.px(8), lock_cy + theme.px(2)],
        180, 360, fill=rgba(theme.palette.accent3, 220), width=1,
    )
    draw.text((lock_x + theme.px(18), y0 + bar_h / 2 - theme.px(9)), url, font=url_font,
              fill=rgba(theme.palette.muted, 255))

    page_x0 = x0 + page_pad
    page_y = y0 + bar_h + page_pad
    cursor = page_y
    bottom = y1 - page_pad
    for i, block in enumerate(blocks):
        appear = _stagger(t, i, len(blocks), spread=0.5)
        alpha = int(255 * appear)
        if alpha <= 0:
            break
        if block.type == "heading":
            draw.text((page_x0, cursor),
                      fit_text(draw, block.text or "", heading_font, page_w), font=heading_font,
                      fill=rgba(theme.palette.text, alpha))
            cursor += u(54)
        elif block.type == "text":
            for line in theme.wrap(block.text or "", body_font, page_w)[:4]:
                if cursor > bottom - u(24):
                    break
                draw.text((page_x0, cursor), line, font=body_font, fill=rgba(theme.palette.text_soft, alpha))
                cursor += u(32)
            cursor += u(10)
        elif block.type == "list":
            for item in [entry for entry in block.items[:4] if entry.strip()]:
                if cursor > bottom - u(24):
                    break
                draw.ellipse(
                    [page_x0, cursor + u(8), page_x0 + u(6), cursor + u(14)],
                    fill=rgba(theme.palette.accent, alpha),
                )
                lines = theme.wrap(item, body_font, page_w - u(24))[:2]
                for j, line in enumerate(lines):
                    draw.text((page_x0 + u(20), cursor + j * u(30)), line,
                              font=body_font, fill=rgba(theme.palette.text_soft, alpha))
                cursor += u(30) * max(1, len(lines))
            cursor += u(8)
        elif block.type == "code":
            lines = [row for row in (block.text or "").split("\n") if row.strip()][:6]
            if not lines:
                continue
            box_h = u(28) + len(lines) * u(22)
            if cursor + box_h > bottom:
                break
            draw.rounded_rectangle(
                [page_x0, cursor, page_x0 + page_w, cursor + box_h],
                radius=u(8), fill=rgba("#0A1118", alpha), outline=rgba(theme.palette.edge_soft, alpha),
            )
            from ..highlight import highlight_lines

            for row, tokens in enumerate(highlight_lines("\n".join(lines), block.language)):
                x = page_x0 + u(14)
                y = cursor + u(14) + row * u(22)
                for chunk, hex_color in tokens:
                    draw.text((x, y), chunk, font=code_font, fill=rgba(hex_color, alpha))
                    x += draw.textlength(chunk, font=code_font)
            cursor += box_h + u(14)
        elif block.type == "table":
            rows = block.rows[:5]
            if not rows:
                continue
            cols = max(1, len(rows[0]))
            col_w = page_w / cols
            for r, row in enumerate(rows):
                if cursor + u(28) > bottom:
                    break
                if r == 0:
                    draw.rounded_rectangle(
                        [page_x0, cursor, page_x0 + page_w, cursor + u(26)],
                        radius=u(5), fill=rgba("#131E29", alpha),
                    )
                for c, cell in enumerate(row[:cols]):
                    draw.text(
                        (page_x0 + u(10) + c * col_w, cursor + u(6)),
                        fit_text(draw, str(cell), small, col_w - u(20)), font=small,
                        fill=rgba(theme.palette.text if r == 0 else theme.palette.text_soft, alpha),
                    )
                draw.line([(page_x0, cursor + u(26)), (page_x0 + page_w, cursor + u(26))],
                          fill=rgba(theme.palette.edge_soft, alpha), width=1)
                cursor += u(28)
            cursor += u(10)
        elif block.type == "badge":
            pill(draw, (page_x0, cursor),
                 fit_text(draw, block.text or "", small, page_w - u(24)), small,
                 theme.palette.accent, "#0E2430", alpha=alpha, border=theme.palette.accent_dim)
            cursor += u(34)
        elif block.type == "input":
            draw.rounded_rectangle(
                [page_x0, cursor, page_x0 + page_w, cursor + u(40)],
                radius=u(7), fill=rgba("#0A1118", alpha), outline=rgba(theme.palette.edge, alpha),
            )
            draw.text((page_x0 + u(12), cursor + u(10)),
                      fit_text(draw, block.text or "", theme.mono(int(17 * ts)), page_w - u(24)),
                      font=theme.mono(int(17 * ts)), fill=rgba(theme.palette.dim, alpha))
            cursor += u(52)

    canvas.alpha_composite(layer)
    return canvas


# --------------------------------------------------------------- stock overlay
def render_stock_overlay(frame: Frame, canvas: Image.Image) -> Image.Image:
    theme = frame.theme
    w, h = theme.width, theme.height
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    bottom = int(h * 0.52)
    for y in range(bottom, h):
        t = (y - bottom) / max(1, h - bottom)
        draw.line([(0, y), (w, y)], fill=rgba("#05080C", int(215 * (t ** 1.4))))
    top_h = int(h * 0.16)
    for y in range(0, top_h):
        t = 1 - y / max(1, top_h)
        draw.line([(0, y), (w, y)], fill=rgba("#05080C", int(120 * (t ** 1.6))))

    heading = frame.scene.heading or ""
    if heading:
        font, lines = theme.fit_heading(heading, w - 2 * theme.margin, max_lines=2, start=52, minimum=32)
        y = h - int(h * 0.22) - int(font.size * 1.2) * len(lines)
        draw.rounded_rectangle(
            [theme.margin, y - theme.px(24), theme.margin + theme.px(52), y - theme.px(19)],
            radius=2, fill=rgba(theme.palette.accent, 255),
        )
        for i, line in enumerate(lines):
            draw.text((theme.margin, y + i * int(font.size * 1.2)), line, font=font,
                      fill=rgba("#F2F7FC", 255))

    credit = frame.scene.stock.credit if frame.scene.stock else None
    if credit:
        font = theme.mono(11)
        label = shorten(f"Footage: Pixabay · {credit}", 60)
        tw = draw.textlength(label, font=font)
        draw.text((w - theme.margin - tw, h - theme.px(34)), label, font=font,
                  fill=rgba("#9FB0C2", 190))
    return overlay
