"""Code editor and terminal scene renderers.

Both render real content: code comes from the plan (and is executed for terminal
scenes), terminal output is captured from an actual run, never invented.
"""

from __future__ import annotations

import re
from PIL import Image, ImageDraw

from ..highlight import highlight_lines, normalise_language
from ..theme import Theme, clamp01, ease
from .draw import new_layer, rgba, text
from .frame import Frame

ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[a-zA-Z]|\x1b\][^\x07]*\x07")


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
        head_font, head_lines = theme.fit_heading(heading, content_w, max_lines=1, start=34, minimum=24)
        head_h = int(head_font.size * 1.55)
        content_h -= head_h
    bar_h = theme.px(44)
    pad_x = theme.px(22)
    pad_y = theme.px(18)
    strip_h = theme.px(40) if scene.caption else 0

    lines = code.content.split("\n") or [""]
    longest = max((len(line) for line in lines), default=1)
    size = 30 if theme.vertical else 26
    while size > 12:
        mono = theme.mono(size)
        advance = mono.getlength("M")
        gutter_w = int(len(str(len(lines))) * advance) + theme.px(20)
        if longest * advance <= content_w - pad_x * 2 - gutter_w:
            break
        size -= 1
    line_h = int(size * 1.62)
    needed = bar_h + pad_y * 2 + len(lines) * line_h + strip_h
    while size > 12 and needed > content_h:
        size -= 1
        line_h = int(size * 1.62)
        needed = bar_h + pad_y * 2 + len(lines) * line_h + strip_h

    mono = theme.mono(size)
    advance = mono.getlength("M")
    gutter_w = int(len(str(len(lines))) * advance) + theme.px(20)
    text_w = content_w - pad_x * 2 - gutter_w
    max_lines = max(1, (content_h - bar_h - pad_y * 2 - strip_h) // line_h)
    truncated = len(lines) > max_lines
    if truncated:
        lines = lines[: max_lines - 1] + ["…"]
        needed = bar_h + pad_y * 2 + len(lines) * line_h + strip_h

    total_h = cy1 - cy0
    RATIO = 0.26 if theme.vertical else 0.22
    box_h = max(int((total_h - head_h) * RATIO), min(total_h - head_h, needed))
    group_top = cy0 + (total_h - head_h - box_h) // 2
    x0, x1 = cx0, cx1
    y0 = group_top + head_h
    y1 = y0 + box_h
    win_w, win_h = x1 - x0, y1 - y0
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
    draw.rounded_rectangle([tab_x, y0 + theme.px(8), tab_x + tab_w, y0 + bar_h], radius=theme.px(7),
                           fill=rgba("#0B1219", 255))
    draw.rounded_rectangle([tab_x, y0 + theme.px(8), tab_x + tab_w, y0 + theme.px(11)], radius=2,
                           fill=rgba(theme.palette.accent, 210))
    draw.text((tab_x + theme.px(14), y0 + bar_h / 2 - theme.px(9)), filename, font=tab_font,
              fill=rgba(theme.palette.text_soft, 255))
    lang = normalise_language(code.language).upper()
    lang_font = theme.mono(12)
    lw = draw.textlength(lang, font=lang_font)
    draw.text((x1 - theme.px(18) - lw, y0 + bar_h / 2 - theme.px(7)), lang, font=lang_font,
              fill=rgba(theme.palette.dim, 255))

    text_x = x0 + pad_x + gutter_w
    text_y = y0 + bar_h + pad_y
    highlighted = highlight_lines("\n".join(lines), code.language)
    total_chars = sum(len(line) for line in lines) + len(lines)
    typed = ease(clamp01(t / 0.58))
    chars_left = int(total_chars * typed)

    for line_no in code.highlight_lines:
        if 1 <= line_no <= len(lines):
            ly = text_y + (line_no - 1) * line_h
            draw.rounded_rectangle(
                [x0 + theme.px(8), ly - theme.px(2), x1 - theme.px(8), ly + line_h - theme.px(2)],
                radius=theme.px(4), fill=rgba(theme.palette.accent, 22),
            )
            draw.rounded_rectangle(
                [x0 + theme.px(8), ly - theme.px(2), x0 + theme.px(10), ly + line_h - theme.px(2)],
                radius=1, fill=rgba(theme.palette.accent, 210),
            )

    cursor_pos: tuple[float, float] | None = None
    for row, tokens in enumerate(highlighted[: len(lines)]):
        ly = text_y + row * line_h
        if ly > y1 - pad_y:
            break
        num = str(row + 1)
        num_font = theme.mono(max(10, size - 2))
        num_w = draw.textlength(num, font=num_font)
        draw.text((x0 + pad_x + gutter_w - theme.px(14) - num_w, ly),
                  num, font=num_font, fill=rgba(theme.palette.dim, 150))
        if chars_left <= 0:
            continue
        x = text_x
        for chunk, color in tokens:
            if chars_left <= 0:
                break
            piece = chunk[:chars_left]
            chars_left -= len(piece)
            if piece:
                draw.text((x, ly), piece, font=mono, fill=rgba(color, 255))
                x += mono.getlength(piece)
            if len(piece) < len(chunk):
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

    canvas.alpha_composite(layer)
    if head_font is not None:
        ImageDraw.Draw(canvas).text((cx0, group_top + theme.px(2)), head_lines[0], font=head_font,
                                    fill=rgba(theme.palette.text, 255))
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
        head_font, head_lines = theme.fit_heading(heading, content_w, max_lines=1, start=34, minimum=24)
        head_h = int(head_font.size * 1.55)
        content_h -= head_h
    bar_h = theme.px(44)
    pad = theme.px(22)
    font_size = 23 if theme.vertical else 21
    mono = theme.mono(font_size)
    line_h = int(font_size * 1.55)
    text_w = content_w - pad * 2

    command = terminal.command or (scene.demo.commands[-1] if scene.demo and scene.demo.commands else "")
    wrapped: list[tuple[str, str]] = []
    for line in terminal.lines:
        for piece in _wrap_mono(strip_ansi(line.text), mono, text_w):
            wrapped.append((piece, line.kind))

    status_h = theme.px(26) if terminal.exit_code is not None else 0
    needed = bar_h + pad * 2 + line_h * (1 + len(wrapped)) + status_h + theme.px(12)
    total_h = cy1 - cy0
    box_h = min(total_h - head_h, max(needed, int((total_h - head_h) * 0.16)))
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
    title_font = theme.mono(14)
    tw = draw.textlength(title, font=title_font)
    draw.text(((x0 + x1 - tw) / 2, y0 + bar_h / 2 - theme.px(8)), title, font=title_font,
              fill=rgba(theme.palette.muted, 255))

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
        font = theme.mono(13)
        color = theme.palette.accent3 if ok else theme.palette.error
        marker = "✓" if ok else "✗"
        draw.text((text_x, y + theme.px(6)), f"{marker} process exited with code {terminal.exit_code}",
                  font=font, fill=rgba(color, 215))

    canvas.alpha_composite(layer)
    if head_font is not None:
        ImageDraw.Draw(canvas).text((cx0, group_top + theme.px(2)), head_lines[0], font=head_font,
                                    fill=rgba(theme.palette.text, 255))
    return canvas
