"""Multi-provider, zero-cost LLM client.

Providers are tried in order and every failure falls through to the next one, so
a rate-limited free tier never breaks a render. All of them speak the OpenAI
chat-completions protocol.
"""

from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass
from typing import Any

import requests

from .logging_utils import get_logger

log = get_logger("ytauto.llm")


@dataclass(frozen=True)
class Provider:
    name: str
    base_url: str
    api_key: str
    model: str
    label: str
    alt_models: tuple[str, ...] = ()

    @property
    def models(self) -> tuple[str, ...]:
        return (self.model, *self.alt_models)


def _env(name: str, default: str = "") -> str:
    return (os.environ.get(name) or default).strip()


def available_providers() -> list[Provider]:
    providers: list[Provider] = []
    if _env("GEMINI_API_KEY"):
        providers.append(
            Provider(
                name="gemini",
                base_url="https://generativelanguage.googleapis.com/v1beta/openai",
                api_key=_env("GEMINI_API_KEY"),
                model=_env("GEMINI_MODEL", "gemini-3.1-flash-lite"),
                label="Gemini",
                alt_models=("gemini-flash-lite-latest", "gemini-3-flash-preview"),
            )
        )
    if _env("GROQ_API_KEY"):
        providers.append(
            Provider(
                name="groq",
                base_url="https://api.groq.com/openai/v1",
                api_key=_env("GROQ_API_KEY"),
                model=_env("GROQ_MODEL", "openai/gpt-oss-120b"),
                label="Groq",
                alt_models=("openai/gpt-oss-20b", "qwen/qwen3.8-27b"),
            )
        )
    if _env("CEREBRAS_API_KEY"):
        providers.append(
            Provider(
                name="cerebras",
                base_url="https://api.cerebras.ai/v1",
                api_key=_env("CEREBRAS_API_KEY"),
                model=_env("CEREBRAS_MODEL", "llama-3.3-70b"),
                label="Cerebras",
            )
        )
    if _env("OPENROUTER_API_KEY"):
        providers.append(
            Provider(
                name="openrouter",
                base_url="https://openrouter.ai/api/v1",
                api_key=_env("OPENROUTER_API_KEY"),
                model=_env("OPENROUTER_MODEL", "nvidia/nemotron-3-ultra-550b-a55b:free"),
                label="OpenRouter",
                alt_models=("google/gemma-4-31b-it:free",),
            )
        )
    if not providers and not _env("OPENAI_API_KEY"):
        # Last resort: a keyless public endpoint. It is rate limited and may be
        # unavailable, which is why the offline planner exists.
        providers.append(
            Provider(
                name="pollinations",
                base_url=_env("POLLINATIONS_BASE_URL", "https://text.pollinations.ai/openai"),
                api_key="anonymous",
                model=_env("POLLINATIONS_MODEL", "openai"),
                label="Pollinations",
            )
        )
    if _env("OPENAI_API_KEY") and _env("OPENAI_BASE_URL"):
        providers.append(
            Provider(
                name="openai-compatible",
                base_url=_env("OPENAI_BASE_URL").rstrip("/"),
                api_key=_env("OPENAI_API_KEY"),
                model=_env("OPENAI_MODEL", "meta-llama/llama-3.3-70b-instruct:free"),
                label="OpenAI-compatible",
            )
        )
    return providers


class LLMUnavailable(RuntimeError):
    pass


class ProviderBroken(RuntimeError):
    """The endpoint answered, but not with an OpenAI-style payload."""


class LLMClient:
    def __init__(self, preferred: str = "auto"):
        all_providers = available_providers()
        if preferred and preferred not in ("auto", ""):
            filtered = [p for p in all_providers if p.name == preferred]
            if not filtered:
                log.warning("requested LLM provider %r is not configured; using auto", preferred)
            else:
                all_providers = filtered
        self.providers = all_providers
        self.session = requests.Session()

    @property
    def configured(self) -> bool:
        return bool(self.providers)

    def describe(self) -> str:
        if not self.providers:
            return "none"
        return ", ".join(f"{p.label}:{p.model}" for p in self.providers)

    def complete(
        self,
        system: str,
        user: str,
        *,
        max_tokens: int = 4000,
        temperature: float = 0.6,
        json_mode: bool = True,
        timeout: int = 180,
    ) -> str:
        if not self.providers:
            raise LLMUnavailable("no LLM provider configured")
        last_error: Exception | None = None
        for provider in self.providers:
            unauthorised = False
            for model in provider.models:
                for attempt in range(3):
                    try:
                        text = self._request(
                            provider, model, system, user, max_tokens, temperature, json_mode, timeout
                        )
                        if text.strip():
                            log.info("LLM response from %s/%s (%d chars)", provider.label, model, len(text))
                            return text
                        raise RuntimeError("empty response")
                    except Exception as exc:  # noqa: BLE001 - fall through to next model
                        last_error = exc
                        status = getattr(getattr(exc, "response", None), "status_code", None)
                        log.warning(
                            "LLM %s/%s attempt %d failed%s: %s",
                            provider.label,
                            model,
                            attempt + 1,
                            f" (HTTP {status})" if status else "",
                            str(exc)[:240],
                        )
                        if status in (401, 403) or isinstance(exc, ProviderBroken):
                            unauthorised = True
                            break
                        if status == 404:
                            break
                        retry_after = getattr(getattr(exc, "response", None), "headers", {}) or {}
                        wait = 2.0 * (attempt + 1)
                        try:
                            wait = min(30.0, max(wait, float(retry_after.get("retry-after", 0))))
                        except (TypeError, ValueError):
                            pass
                        if status == 400:
                            break  # malformed generation; a different model may do better
                        time.sleep(wait)
                if unauthorised:
                    break
        raise LLMUnavailable(str(last_error) if last_error else "all providers failed")

    def _request(
        self,
        provider: Provider,
        model: str,
        system: str,
        user: str,
        max_tokens: int,
        temperature: float,
        json_mode: bool,
        timeout: int,
    ) -> str:
        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        headers = {
            "Authorization": f"Bearer {provider.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        response = self.session.post(
            f"{provider.base_url.rstrip('/')}/chat/completions",
            headers=headers,
            data=json.dumps(payload),
            timeout=timeout,
        )
        if response.status_code >= 400:
            raise RuntimeError(f"{provider.label} HTTP {response.status_code}: {response.text[:300]}")
        content_type = response.headers.get("content-type", "")
        if "json" not in content_type:
            raise ProviderBroken(
                f"{provider.label} returned {content_type or 'no content-type'}: {response.text[:160]!r}"
            )
        data = response.json()
        return data["choices"][0]["message"]["content"]


_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)```", re.S)


def extract_json(text: str) -> Any:
    """Parse JSON from a model response, tolerating fences and trailing commas."""
    text = text.strip()
    fence = _FENCE_RE.search(text)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    start = text.find("{")
    if start < 0:
        start = text.find("[")
    if start < 0:
        raise ValueError("no JSON object in response")
    depth = 0
    in_string = False
    escape = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in "{[":
            depth += 1
        elif char in "}]":
            depth -= 1
            if depth == 0:
                candidate = text[start : index + 1]
                try:
                    return json.loads(candidate)
                except json.JSONDecodeError:
                    repaired = re.sub(r",\s*([}\]])", r"\1", candidate)
                    return json.loads(repaired)
    raise ValueError("unbalanced JSON in response")
