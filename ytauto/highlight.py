"""Syntax highlighting with Pygments, mapped onto the video theme."""

from __future__ import annotations

from functools import lru_cache

from pygments import lex
from pygments.lexers import get_lexer_by_name, guess_lexer
from pygments.token import Comment, Keyword, Name, Number, Operator, Punctuation, String, Token
from pygments.util import ClassNotFound

from .theme import PALETTE

LANGUAGE_ALIASES = {
    "py": "python",
    "python3": "python",
    "js": "javascript",
    "ts": "typescript",
    "tsx": "tsx",
    "jsx": "jsx",
    "sh": "bash",
    "shell": "bash",
    "zsh": "bash",
    "console": "bash",
    "yml": "yaml",
    "md": "markdown",
    "docker": "docker",
    "dockerfile": "docker",
    "golang": "go",
    "rs": "rust",
    "c++": "cpp",
    "c#": "csharp",
    "cs": "csharp",
    "text": "text",
    "plaintext": "text",
    "txt": "text",
    "jsonc": "json",
}

SUPPORTED = {
    "python", "javascript", "typescript", "tsx", "jsx", "bash", "json", "yaml",
    "toml", "sql", "go", "rust", "java", "c", "cpp", "csharp", "ruby", "php",
    "html", "css", "docker", "makefile", "markdown", "text", "diff",
}


def normalise_language(language: str | None) -> str:
    if not language:
        return "text"
    lang = language.strip().lower()
    lang = LANGUAGE_ALIASES.get(lang, lang)
    return lang if lang in SUPPORTED else "text"


@lru_cache(maxsize=64)
def _lexer(language: str):
    lang = normalise_language(language)
    if lang == "text":
        return None
    try:
        return get_lexer_by_name(lang, stripnl=False, stripall=False, ensurenl=False)
    except ClassNotFound:
        try:
            return guess_lexer("")
        except Exception:
            return None


def color_for(token_type) -> str:
    if token_type in Comment:
        return PALETTE.com
    if token_type in Keyword:
        return PALETTE.kw
    if token_type in String:
        return PALETTE.str_
    if token_type in Number:
        return PALETTE.num
    if token_type in Name.Function or token_type in Name.Function.Magic:
        return PALETTE.fn
    if token_type in Name.Class or token_type in Name.Builtin or token_type in Name.Exception:
        return PALETTE.cls
    if token_type in Name.Decorator:
        return PALETTE.warn
    if token_type in Name.Tag:
        return PALETTE.kw
    if token_type in Name.Attribute:
        return PALETTE.fn
    if token_type in Operator:
        return PALETTE.op
    if token_type in Punctuation:
        return PALETTE.punc
    if token_type in Token.Name:
        return PALETTE.text_soft
    return PALETTE.text_soft


def highlight_lines(code: str, language: str | None) -> list[list[tuple[str, str]]]:
    """Return per-line token runs: ``[[(text, color), ...], ...]``."""
    code = code.replace("\r\n", "\n").replace("\r", "\n")
    lexer = _lexer(normalise_language(language))
    lines: list[list[tuple[str, str]]] = [[]]
    if lexer is None:
        for line in code.split("\n"):
            lines.append([(line, PALETTE.text_soft)])
        return lines[:-1] if lines and not lines[0] else lines

    try:
        for token_type, value in lex(code, lexer):
            color = color_for(token_type)
            parts = value.split("\n")
            for i, part in enumerate(parts):
                if i > 0:
                    lines.append([])
                if part:
                    lines[-1].append((part, color))
    except Exception:
        return [[(line, PALETTE.text_soft)] for line in code.split("\n")]

    if len(lines) > 1 and not lines[-1]:
        lines.pop()
    return lines
