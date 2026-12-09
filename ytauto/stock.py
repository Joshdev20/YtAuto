"""Pixabay stock footage client.

Stock is a supporting element, never filler: if a search returns nothing usable
the scene is rendered as a motion graphic instead. Every clip that is used is
recorded in the artifact credits with its author and page URL.
"""

from __future__ import annotations

import hashlib
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import requests

from .logging_utils import get_logger

log = get_logger("ytauto.stock")

API_URL = "https://pixabay.com/api/videos/"
MAX_DOWNLOAD_BYTES = 45 * 1024 * 1024
MIN_DURATION = 3.0


@dataclass
class StockClip:
    path: Path
    clip_id: int
    credit: str
    page_url: str
    query: str
    duration: float
    width: int
    height: int


STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "into", "over", "their",
    "about", "which", "while", "when", "what", "have", "been", "were", "they",
    "your", "more", "than", "then", "also", "only", "very", "much", "some",
}


def _tokens(text: str) -> set[str]:
    words = {
        word for word in re.findall(r"[a-z0-9]+", (text or "").lower())
        if len(word) >= 4 and word not in STOPWORDS
    }
    # "servers" and "server" must match: Pixabay tags are not consistent.
    return words | {word[:-1] for word in words if word.endswith("s") and len(word) > 5}


TECH_TAGS = {
    "server", "servers", "datacenter", "data", "code", "coding", "programming", "programmer",
    "developer", "software", "computer", "computers", "laptop", "keyboard", "typing", "screen",
    "monitor", "technology", "tech", "digital", "network", "networking", "internet", "cloud",
    "security", "hacker", "cyber", "chip", "chips", "hardware", "motherboard", "circuit",
    "robot", "robotics", "artificial", "intelligence", "machine", "algorithm", "database",
    "startup", "office", "business", "analytics", "graph", "dashboard", "engineer", "engineers",
    "electronics", "cable", "cables", "rack", "racks", "terminal", "linux", "windows", "apple",
    "google", "microsoft", "phone", "smartphone", "tablet", "vr", "ai", "crypto", "blockchain",
}


def is_relevant(query: str, tags: str) -> bool:
    """A clip qualifies only when its tags share a query word and read as tech.

    Pixabay happily returns an underwater diver for "data center Windows servers".
    That clip matched on a stray tag, so a shared word alone is not enough: the
    tags must also contain technology vocabulary. Otherwise the scene gets no
    footage and falls back to a diagram.
    """
    clip_tags = _tokens(tags)
    if not clip_tags & TECH_TAGS:
        return False
    return bool(_tokens(query) & clip_tags)


def _probe(path: Path) -> tuple[float, int, int]:
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,duration:format=duration",
            "-of", "default=noprint_wrappers=1", str(path),
        ],
        capture_output=True, text=True, timeout=30,
    )
    if result.returncode != 0:
        return 0.0, 0, 0
    values: dict[str, str] = {}
    for line in result.stdout.splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip()
    duration = 0.0
    for key in ("duration", "DURATION"):
        try:
            duration = float(values.get(key, "0") or 0)
            if duration:
                break
        except ValueError:
            continue
    try:
        width = int(values.get("width", 0) or 0)
        height = int(values.get("height", 0) or 0)
    except ValueError:
        width = height = 0
    return duration, width, height


class StockLibrary:
    def __init__(self, cache_dir: Path, enabled: bool = True):
        self.cache_dir = cache_dir / "stock"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.api_key = (os.environ.get("PIXABAY_API_KEY") or "").strip()
        self.enabled = enabled and bool(self.api_key)
        self.credits: list[str] = []
        if enabled and not self.api_key:
            log.warning("PIXABAY_API_KEY is not set; stock scenes will become motion graphics")
        self.session = requests.Session()

    def search(self, query: str) -> StockClip | None:
        if not self.enabled or not query.strip():
            return None
        try:
            response = self.session.get(
                API_URL,
                params={
                    "key": self.api_key,
                    "q": query[:100],
                    "per_page": 12,
                    "page": 1,
                    "safesearch": "true",
                    "video_type": "film",
                    "order": "popular",
                    "min_width": 1280,
                },
                timeout=25,
            )
            if response.status_code != 200:
                log.warning("Pixabay search failed: HTTP %s", response.status_code)
                return None
            hits = response.json().get("hits", [])
        except Exception as exc:  # noqa: BLE001
            log.warning("Pixabay search error: %s", exc)
            return None

        candidates = []
        skipped = 0
        for hit in hits:
            if not is_relevant(query, hit.get("tags") or ""):
                skipped += 1
                continue
            videos = hit.get("videos") or {}
            for key in ("large", "medium", "small"):
                variant = videos.get(key)
                if not variant or not variant.get("url"):
                    continue
                size = int(variant.get("size") or 0)
                if size and size > MAX_DOWNLOAD_BYTES:
                    continue
                if int(variant.get("width") or 0) < 960:
                    continue
                candidates.append((key, hit, variant))
                break
        if not candidates:
            log.info("no relevant Pixabay clip for %r (%s hits skipped)", query, skipped)
            return None

        # Prefer longer, higher resolution clips.
        candidates.sort(
            key=lambda item: (
                {"large": 0, "medium": 1, "small": 2}[item[0]],
                -int(item[1].get("duration") or 0),
            )
        )
        for key, hit, variant in candidates[:4]:
            clip = self._download(hit, variant, query)
            if clip:
                return clip
        return None

    def _download(self, hit: dict, variant: dict, query: str) -> StockClip | None:
        clip_id = int(hit.get("id") or 0)
        url = variant["url"]
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]
        target = self.cache_dir / f"{clip_id}-{digest}.mp4"
        if not target.exists() or target.stat().st_size < 50_000:
            try:
                with self.session.get(url, stream=True, timeout=90) as response:
                    response.raise_for_status()
                    written = 0
                    tmp = target.with_suffix(".part")
                    with open(tmp, "wb") as handle:
                        for chunk in response.iter_content(chunk_size=1 << 20):
                            if not chunk:
                                continue
                            written += len(chunk)
                            if written > MAX_DOWNLOAD_BYTES:
                                raise RuntimeError("clip too large")
                            handle.write(chunk)
                    tmp.replace(target)
            except Exception as exc:  # noqa: BLE001
                log.warning("clip download failed: %s", exc)
                target.unlink(missing_ok=True)
                return None

        duration, width, height = _probe(target)
        if duration < MIN_DURATION:
            log.info("clip %s too short (%.1fs)", clip_id, duration)
            return None
        credit = f"{hit.get('user', 'unknown')} (pixabay.com)"
        page_url = hit.get("pageURL", "")
        if credit not in self.credits:
            self.credits.append(f"{credit} — {page_url}")
        log.info("stock clip %s for %r (%.1fs, %dx%d)", clip_id, query, duration, width, height)
        return StockClip(
            path=target,
            clip_id=clip_id,
            credit=hit.get("user", "Pixabay"),
            page_url=page_url,
            query=query,
            duration=duration,
            width=width,
            height=height,
        )
