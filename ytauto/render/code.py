"""Code editor and terminal scene renderers.

Both render real content: code comes from the plan (and is executed for terminal
scenes), terminal output is captured from an actual run, never invented.
"""

from __future__ import annotations

import re
from PIL import Image, ImageDraw

from ..highlight import highlight_lines, normalise_language
from ..theme import Theme, clamp01, ease
from . import motion as mot
from .draw import new_layer, rgba, text, text_mid
from .frame import Frame

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07]*\x07")

# Text layout is deterministic for a given frame size and content but expensive
# (glyph metrics per character), so it is computed once per scene, not per frame.
_LAYOUT_CACHE: dict[tuple, tuple] = {}
_LAYOUT_CACHE_LIMIT = 48


def _cached(key: tuple, build):
    found = _LAYOUT_CACHE.get(key)
    if found is not None:
        return found
    if len(_LAYOUT_CACHE) >= _LAYOUT_CACHE_LIMIT:
        _LAYOUT_CACHE.clear()
    value = build()
    _LAYOUT_CACHE[key] = value
    return value


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text).replace("\r", "")


def _wrap_mono(text: str, font, max_width: float) -> list[str]:
    if not text:
        return [""]
    lines: list[str] = []
    for raw in text.split("\n"):
        raw = raw.rstrip()
        if not raw:
            lines.append("")
            continue
        current = ""
        for char in raw:
            if font.getlength(current + char) > max_width and current:
                lines.append(current)
                current = char
            else:
                current += char
        lines.append(current)
    return lines


def _wrap_tokens(tokens, font, max_width: float, indent: str = ""):
    """Wrap a highlighted token stream into rows, breaking at spaces where possible."""
    chars: list[tuple[str, tuple]] = [(char, color) for chunk, color in tokens for char in chunk]
    rows: list[list[tuple[str, tuple]]] = []
    current: list[tuple[str, tuple]] = []
    width = 0.0
    for char, color in chars:
        char_w = font.getlength(char)
        if current and width + char_w > max_width:
            cut = None
            for index in range(len(current) - 1, max(0, len(current) - 40), -1):
                if current[index][0] == " ":
                    cut = index
                    break
            if cut is not None:
                rows.append(current[:cut])
                rest = current[cut + 1:]
                current = [(char_, color_) for char_, color_ in rest] + [(char, color)]
            else:
                rows.append(current)
                current = [(char, color)]
            width = sum(font.getlength(item[0]) for item in current)
            continue
        current.append((char, color))
        width += char_w
    rows.append(current)

    if indent:
        prefix = [(char, "#8892A0") for char in indent]
        rows = [rows[0]] + [prefix + row for row in rows[1:]]
    return rows or [[]]


def render_code(frame: Frame, t: float, clock: float, canvas: Image.Image) -> Image.Image:
    theme = frame.theme
    scene = frame.scene
    code = scene.code
    if code is None:
        return canvas

    cx0, cy0, cx1, cy1 = frame.content
    content_w, content_h = cx1 - cx0, cy1 - cy0
    heading = scene.heading or ""
    head_font = None
    head_h = 0
    if heading:
        head_font, head_lines = theme.fit_heading(
            heading, content_w, max_lines=1,
            start=44 if theme.vertical else 50, minimum=30,
        )
        head_h = int(head_font.size * 1.55)
        content_h -= head_h
    bar_h = theme.px(44)
    pad_x = theme.px(22)
    pad_y = theme.px(18)
    strip_h = theme.px(40) if scene.caption else 0

    lines = code.content.split("\n") or [""]
    highlighted = highlight_lines("\n".join(lines), code.language)

    def layout(size: int):
        font = theme.mono(size)
        advance = font.getlength("M")
        gutter = int(len(str(len(lines))) * advance) + theme.px(20)
        width = content_w - pad_x * 2 - gutter
        rows: list[tuple[int, bool, list[tuple[str, tuple]], int]] = []
        for index, tokens in enumerate(highlighted, 1):
            source = lines[index - 1] if index - 1 < len(lines) else ""
            depth = min(8, len(source) - len(source.lstrip()))
            offset = int(font.getlength(" ") * depth)
            for part, pieces in enumerate(_wrap_tokens(tokens, font, width - offset)):
                rows.append((index, part > 0, pieces, offset))
        height = int(size * 1.62)
        total = bar_h + pad_y * 2 + len(rows) * height + strip_h
        return font, gutter, width, rows, height, total

    def build_layout():
        # Largest size that still fits: vertical shorts get much bigger type than
        # 16:9, and long lines wrap instead of forcing the text smaller.
        size = 44 if theme.vertical else 34
        mono_, gutter, text_w_, rows_, line_h_, needed_ = layout(size)
        while size > 14 and needed_ > content_h:
            size -= 2
            mono_, gutter, text_w_, rows_, line_h_, needed_ = layout(size)
        max_rows_ = max(1, (content_h - bar_h - pad_y * 2 - strip_h) // line_h_)
        if len(rows_) > max_rows_:
            rows_ = rows_[: max_rows_ - 1] + [(0, False, [("…", theme.palette.dim)], 0)]
            needed_ = bar_h + pad_y * 2 + len(rows_) * line_h_ + strip_h
        return mono_, gutter, text_w_, rows_, line_h_, needed_, size

    key = (
        "code", theme.width, theme.height, content_w, content_h, strip_h,
        code.language, code.filename or "", code.content,
    )
    mono, gutter_w, text_w, rows, line_h, needed, size = _cached(key, build_layout)

    total_h = cy1 - cy0
    box_h = min(total_h - head_h, needed)
    group_top = cy0 + (total_h - head_h - box_h) // 2
    x0, x1 = cx0, cx1
    y0 = group_top + head_h
    y1 = y0 + box_h
    win_w = x1 - x0
    layer, draw = new_layer(canvas.size)
    radius = theme.px(14)

    draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=rgba("#0B1219", 255),
                           outline=rgba(theme.palette.edge, 255), width=1)
    draw.rounded_rectangle([x0, y0, x1, y0 + bar_h + radius], radius=radius, fill=rgba("#101A24", 255))
    draw.rectangle([x0, y0 + bar_h, x1, y0 + bar_h + radius], fill=rgba("#101A24", 255))
    draw.line([(x0, y0 + bar_h), (x1, y0 + bar_h)], fill=rgba(theme.palette.edge_soft, 255), width=1)
    for i, color in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
        cx = x0 + theme.px(20) + i * theme.px(17)
        r = theme.px(4.6)
        draw.ellipse([cx - r, y0 + bar_h / 2 - r, cx + r, y0 + bar_h / 2 + r], fill=rgba(color, 255))

    filename = code.filename or {
        "python": "main.py", "javascript": "index.js", "typescript": "index.ts",
        "bash": "script.sh", "json": "data.json", "yaml": "config.yml",
        "go": "main.go", "rust": "main.rs", "sql": "query.sql",
    }.get(normalise_language(code.language), "snippet.txt")
    tab_font = theme.mono(15)
    tab_w = draw.textlength(filename, font=tab_font) + theme.px(40)
    tab_x = x0 + theme.px(92)
    tab_top = y0 + theme.px(8)
    tab_bottom = y0 + bar_h
    tab_mid = (tab_top + tab_bottom) / 2
    draw.rounded_rectangle([tab_x, tab_top, tab_x + tab_w, tab_bottom], radius=theme.px(7),
                           fill=rgba("#0B1219", 255))
    draw.rounded_rectangle([tab_x, tab_top, tab_x + tab_w, tab_top + max(2, theme.px(3))], radius=2,
                           fill=rgba(theme.palette.accent, 210))
    text_mid(draw, (tab_x + theme.px(14), tab_mid), filename, tab_font,
              rgba(theme.palette.text_soft, 255))
    lang = normalise_language(code.language).upper()
    lang_font = theme.mono(12)
    lw = draw.textlength(lang, font=lang_font)
    text_mid(draw, (x1 - theme.px(18) - lw, tab_mid), lang, lang_font,
              rgba(theme.palette.dim, 255))

    text_x = x0 + pad_x + gutter_w
    text_y = y0 + bar_h + pad_y
    total_chars = sum(len(piece) for _, _, pieces, _ in rows for piece, _ in pieces) + len(rows)
    typed = ease(clamp01(t / 0.58))
    chars_left = int(total_chars * typed)

    for row, (source_line, _, _, _) in enumerate(rows):
        if source_line in code.highlight_lines:
            ly = text_y + row * line_h
            draw.rounded_rectangle(
                [x0 + theme.px(8), ly - theme.px(2), x1 - theme.px(8), ly + line_h - theme.px(2)],
                radius=theme.px(4), fill=rgba(theme.palette.accent, 22),
            )
            draw.rounded_rectangle(
                [x0 + theme.px(8), ly - theme.px(2), x0 + theme.px(10), ly + line_h - theme.px(2)],
                radius=1, fill=rgba(theme.palette.accent, 210),
            )

    num_font = theme.mono(max(10, size - 3))
    cursor_pos: tuple[float, float] | None = None
    for row, (source_line, continuation, pieces, offset) in enumerate(rows):
        ly = text_y + row * line_h
        if ly > y1 - pad_y:
            break
        if source_line and not continuation:
            num = str(source_line)
            num_w = draw.textlength(num, font=num_font)
            draw.text((x0 + pad_x + gutter_w - theme.px(14) - num_w, ly),
                      num, font=num_font, fill=rgba(theme.palette.dim, 150))
        if chars_left <= 0:
            continue
        x = text_x + offset
        for piece, color in pieces:
            if chars_left <= 0:
                break
            shown = piece[:chars_left]
            chars_left -= len(shown)
            if shown:
                draw.text((x, ly), shown, font=mono, fill=rgba(color, 255))
                x += mono.getlength(shown)
            if len(shown) < len(piece):
                cursor_pos = (x, ly)
        chars_left -= 1
        if chars_left >= 0:
            cursor_pos = (x, ly)

    if cursor_pos and (clock % 1.05) < 0.62:
        cx, cy = cursor_pos
        draw.rectangle(
            [cx + theme.px(1), cy + theme.px(2),
             cx + theme.px(1) + theme.px(size * 0.52), cy + line_h - theme.px(3)],
            fill=rgba(theme.palette.accent, 220),
        )

    if scene.caption:
        draw.rounded_rectangle([x0, y1 - strip_h, x1, y1], radius=radius, fill=rgba("#0A1119", 255))
        draw.rectangle([x0, y1 - strip_h, x1, y1 - strip_h + radius], fill=rgba("#0A1119", 255))
        draw.line([(x0, y1 - strip_h), (x1, y1 - strip_h)], fill=rgba(theme.palette.edge_soft, 255))
        font = theme.mono(13)
        label = scene.caption
        while draw.textlength(label, font=font) > win_w - theme.px(40) and len(label) > 8:
            label = label[:-2] + "…"
        draw.text((x0 + theme.px(20), y1 - strip_h + theme.px(12)), label, font=font,
                  fill=rgba(theme.palette.muted, 255))

    if head_font is not None:
        mot.kinetic_line(layer, (cx0, group_top + theme.px(2)), head_lines[0], head_font,
                         theme.palette.text, t, 0, len(head_lines[0].split(" ")),
                         spread=0.22, rise=theme.style.rise * 0.7,
                         overshoot=theme.style.spring, accent=theme.palette.accent)

    enter = clamp01(t / 0.4)
    settle = mot.spring(enter, damping=6.0, frequency=8.5)
    offset = int((1 - settle) * theme.px(48))
    mot.shine(layer, (x0, y0 + offset, x1, y1 + offset), (enter - 0.35) / 0.4, alpha=24)
    if enter < 0.999:
        layer = mot.fade(layer, enter)
    canvas.alpha_composite(layer, (0, offset))
    return canvas


def render_terminal(frame: Frame, t: float, clock: float, canvas: Image.Image) -> Image.Image:
    theme = frame.theme
    scene = frame.scene
    terminal = scene.terminal
    if terminal is None:
        return canvas

    cx0, cy0, cx1, cy1 = frame.content
    content_w, content_h = cx1 - cx0, cy1 - cy0
    heading = scene.heading or ""
    head_font = None
    head_h = 0
    if heading:
        head_font, head_lines = theme.fit_heading(
            heading, content_w, max_lines=1,
            start=44 if theme.vertical else 50, minimum=30,
        )
        head_h = int(head_font.size * 1.55)
        content_h -= head_h
    bar_h = theme.px(44)
    pad = theme.px(22)
    command = terminal.command or (scene.demo.commands[-1] if scene.demo and scene.demo.commands else "")
    status_h = theme.px(26) if terminal.exit_code is not None else 0
    text_w = content_w - pad * 2
    total_h = cy1 - cy0

    def _fit(candidate: int) -> tuple[int, object, int, list[tuple[str, str]], int]:
        font = theme.mono(candidate)
        step = int(candidate * 1.55)
        rows: list[tuple[str, str]] = []
        for line in terminal.lines:
            for piece in _wrap_mono(strip_ansi(line.text), font, text_w):
                rows.append((piece, line.kind))
        height = bar_h + pad * 2 + step * (1 + len(rows)) + status_h + theme.px(12)
        return step, font, candidate, rows, height

    target_h = int((total_h - head_h) * 0.62)

    def build_fit():
        chosen = (int(24 * 1.55), theme.mono(24), 24, [], 0)
        for candidate in range(42 if theme.vertical else 34, 15, -2):
            step, font, size_try, rows, height = _fit(candidate)
            chosen = (step, font, size_try, rows, height)
            if height <= target_h:
                break
        return chosen

    fit_key = (
        "term", theme.width, theme.height, content_w, content_h, status_h,
        command, tuple((line.kind, line.text) for line in terminal.lines),
    )
    line_h, mono, font_size, wrapped, needed = _cached(fit_key, build_fit)
    floor = 0.18 if theme.vertical else 0.16
    box_h = min(total_h - head_h, max(needed, int((total_h - head_h) * floor)))
    group_top = cy0 + (total_h - head_h - box_h) // 2
    x0, x1 = cx0, cx1
    y0 = group_top + head_h
    y1 = y0 + box_h
    win_w, win_h = x1 - x0, y1 - y0
    layer, draw = new_layer(canvas.size)
    radius = theme.px(14)
    draw.rounded_rectangle([x0, y0, x1, y1], radius=radius, fill=rgba("#080D13", 255),
                           outline=rgba(theme.palette.edge, 255), width=1)
    draw.rounded_rectangle([x0, y0, x1, y0 + bar_h + radius], radius=radius, fill=rgba("#0E1721", 255))
    draw.rectangle([x0, y0 + bar_h, x1, y0 + bar_h + radius], fill=rgba("#0E1721", 255))
    draw.line([(x0, y0 + bar_h), (x1, y0 + bar_h)], fill=rgba(theme.palette.edge_soft, 255), width=1)
    for i, color in enumerate(("#FF5F57", "#FEBC2E", "#28C840")):
        cx = x0 + theme.px(20) + i * theme.px(17)
        r = theme.px(4.6)
        draw.ellipse([cx - r, y0 + bar_h / 2 - r, cx + r, y0 + bar_h / 2 + r], fill=rgba(color, 255))
    title = terminal.cwd or "bash"
    title_font = theme.mono(16)
    tw = draw.textlength(title, font=title_font)
    text_mid(draw, ((x0 + x1 - tw) / 2, y0 + bar_h / 2), title, title_font,
              rgba(theme.palette.muted, 255))

    text_x = x0 + pad
    top = y0 + bar_h + pad
    bottom = y1 - pad - status_h
    prompt = "$"
    typed = ease(clamp01(t / 0.3))
    shown = command[: int(len(command) * typed)]
    prompt_font = theme.mono_bold(font_size)
    draw.text((text_x, top), prompt, font=prompt_font, fill=rgba(theme.palette.accent3, 255))
    cmd_x = text_x + mono.getlength(prompt + " ")
    draw.text((cmd_x, top), shown, font=mono, fill=rgba(theme.palette.text, 255))
    if typed < 1 or (not terminal.lines and (clock % 1.0) < 0.6):
        cx = cmd_x + mono.getlength(shown)
        draw.rectangle([cx + theme.px(1), top + theme.px(3), cx + theme.px(9), top + line_h - theme.px(3)],
                       fill=rgba(theme.palette.text_soft, 200))

    start_y = top + line_h + theme.px(10)
    max_visible = max(1, (bottom - start_y) // line_h)
    reveal_start = 0.32
    reveal = clamp01((t - reveal_start) / 0.55)
    visible_count = int(len(wrapped) * reveal) if wrapped else 0
    if wrapped and t > reveal_start:
        visible_count = max(2, visible_count)
    window = wrapped[:visible_count]
    if len(window) > max_visible:
        window = window[-max_visible:]
    colors = {
        "out": theme.palette.text_soft,
        "err": theme.palette.error,
        "ok": theme.palette.accent3,
        "dim": theme.palette.dim,
        "cmd": theme.palette.text,
    }
    y = start_y
    for value, kind in window:
        draw.text((text_x, y), value, font=mono, fill=rgba(colors.get(kind, theme.palette.text_soft), 255))
        y += line_h

    if terminal.exit_code is not None and t > 0.88:
        ok = terminal.exit_code == 0
        font = theme.mono(16 if theme.vertical else 18)
        color = theme.palette.accent3 if ok else theme.palette.error
        marker = "✓" if ok else "✗"
        draw.text((text_x, y + theme.px(6)), f"{marker} process exited with code {terminal.exit_code}",
                  font=font, fill=rgba(color, 215))

    if head_font is not None:
        mot.kinetic_line(layer, (cx0, group_top + theme.px(2)), head_lines[0], head_font,
                         theme.palette.text, t, 0, len(head_lines[0].split(" ")),
                         spread=0.22, rise=theme.style.rise * 0.7,
                         overshoot=theme.style.spring, accent=theme.palette.accent)

    enter = clamp01(t / 0.4)
    settle = mot.spring(enter, damping=6.0, frequency=8.5)
    offset = int((1 - settle) * theme.px(48))
    mot.shine(layer, (x0, y0 + offset, x1, y1 + offset), (enter - 0.35) / 0.4, alpha=24)
    if enter < 0.999:
        layer = mot.fade(layer, enter)
    canvas.alpha_composite(layer, (0, offset))
    return canvas
