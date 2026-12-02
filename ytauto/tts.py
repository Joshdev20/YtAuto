"""Kokoro text-to-speech with an espeak-ng emergency fallback.

The model is downloaded once per runner (cached by GitHub Actions) and every
narration line is cached by a content hash so a retried render does not repeat
work.
"""

from __future__ import annotations

import hashlib
import re
import subprocess
import wave
from pathlib import Path

import numpy as np

from .logging_utils import get_logger

log = get_logger("ytauto.tts")

KOKORO_MODEL_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/"
    "kokoro-v1.0.int8.onnx"
)
KOKORO_VOICES_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.1/"
    "voices-v1.0.bin"
)
MODEL_MIN_BYTES = 60_000_000
VOICES_MIN_BYTES = 10_000_000

ABBREVIATIONS = {
    r"\be\.g\.\s*": "for example, ",
    r"\bi\.e\.\s*": "that is, ",
    r"\betc\.\s*": "et cetera. ",
    r"\bvs\.\s*": "versus ",
    r"\bw/": "with ",
    r"\bw/o": "without ",
    r"->": " to ",
    r"=>": " means ",
    r"\s&\s": " and ",
    r"%": " percent",
    r"\bAPI\b": "A P I",
    r"\bAPIs\b": "A P Is",
    r"\bHTTP\b": "H T T P",
    r"\bHTTPS\b": "H T T P S",
    r"\bSQL\b": "S Q L",
    r"\bJSON\b": "Jason",
    r"\bYAML\b": "Yammel",
    r"\bCLI\b": "C L I",
    r"\bSDK\b": "S D K",
    r"\bCPU\b": "C P U",
    r"\bGPU\b": "G P U",
    r"\bRAM\b": "ram",
    r"\bURL\b": "U R L",
    r"\bURLs\b": "U R Ls",
    r"\bCI\b": "C I",
    r"\bCD\b": "C D",
    r"\bOS\b": "O S",
    r"\bLLM\b": "L L M",
    r"\bLLMs\b": "L L Ms",
    r"\bTTS\b": "T T S",
}


def normalise_for_speech(text: str) -> str:
    text = text.replace("\u2019", "'").replace("\u201c", '"').replace("\u201d", '"')
    text = text.replace("\u2013", ", ").replace("\u2014", ", ")
    for pattern, replacement in ABBREVIATIONS.items():
        text = re.sub(pattern, replacement, text)
    text = re.sub(r"[*_#>]+", " ", text)
    text = re.sub(r"\(([^)]*)\)", r", \1, ", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s+([,.!?;:])", r"\1", text)
    return text.strip()


def _download(url: str, dest: Path, minimum: int) -> None:
    import requests

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")
    log.info("downloading %s", dest.name)
    with requests.get(url, stream=True, timeout=120) as response:
        response.raise_for_status()
        with open(tmp, "wb") as handle:
            for chunk in response.iter_content(chunk_size=1 << 20):
                if chunk:
                    handle.write(chunk)
    if tmp.stat().st_size < minimum:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"download too small: {dest.name}")
    tmp.replace(dest)


def ensure_kokoro_files(model_dir: Path) -> tuple[Path, Path]:
    import os

    model = Path(os.environ.get("KOKORO_MODEL_PATH") or model_dir / "kokoro-v1.0.int8.onnx")
    voices = Path(os.environ.get("KOKORO_VOICES_PATH") or model_dir / "voices-v1.0.bin")
    if not model.exists() or model.stat().st_size < MODEL_MIN_BYTES:
        _download(KOKORO_MODEL_URL, model, MODEL_MIN_BYTES)
    if not voices.exists() or voices.stat().st_size < VOICES_MIN_BYTES:
        _download(KOKORO_VOICES_URL, voices, VOICES_MIN_BYTES)
    return model, voices


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as handle:
        frames = handle.getnframes()
        rate = handle.getframerate()
    return frames / float(rate or 1)


SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")
PAUSE_SENTENCE = 0.26
TRIM_THRESHOLD = 0.008
LEAD_IN = 0.05


def _trim(data: "np.ndarray", rate: int, pad: float = 0.03) -> "np.ndarray":
    loud = np.abs(data) > TRIM_THRESHOLD
    if not loud.any():
        return data
    indices = np.flatnonzero(loud)
    start = max(0, indices[0] - int(pad * rate))
    end = min(len(data), indices[-1] + int(pad * rate))
    return data[start:end]


class Narrator:
    """Synthesises narration WAV files, preferring Kokoro and degrading to espeak."""

    def __init__(self, model_dir: Path, cache_dir: Path, voice: str = "am_michael",
                 speed: float = 1.05):
        self.model_dir = model_dir
        self.cache_dir = cache_dir / "tts"
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.voice = voice
        self.speed = speed
        self._kokoro = None
        self._kokoro_failed = False
        self.engine = "kokoro"

    def _load_kokoro(self):
        if self._kokoro is not None:
            return self._kokoro
        if self._kokoro_failed:
            return None
        try:
            from kokoro_onnx import Kokoro

            model, voices = ensure_kokoro_files(self.model_dir)
            self._kokoro = Kokoro(str(model), str(voices))
            log.info("Kokoro TTS ready (voice=%s, speed=%.2f)", self.voice, self.speed)
        except Exception as exc:  # noqa: BLE001
            log.error("Kokoro unavailable, falling back to espeak-ng: %s", exc)
            self._kokoro_failed = True
            self.engine = "espeak-ng"
            return None
        return self._kokoro

    def synth(self, text: str, out_path: Path) -> float:
        """Speak a paragraph sentence by sentence with real pauses between them.

        Kokoro concatenates every clause in one breath, which reads as rushed.
        Short per-sentence clips joined with a pause give the narration a rhythm
        that sounds like a person reading, not a machine draining a buffer.
        """
        spoken = normalise_for_speech(text)
        if not spoken:
            spoken = "."
        sentences = [part.strip() for part in SENTENCE_SPLIT.split(spoken) if part.strip()]
        if not sentences:
            sentences = [spoken]
        key = hashlib.sha256(
            f"v2|{self.voice}|{self.speed}|{spoken}".encode("utf-8")
        ).hexdigest()[:24]
        cached = self.cache_dir / f"{key}.wav"
        if cached.exists() and cached.stat().st_size > 1000:
            if cached != out_path:
                import shutil

                shutil.copyfile(cached, out_path)
            return wav_duration(out_path)

        out_path.parent.mkdir(parents=True, exist_ok=True)
        if self._load_kokoro() is not None:
            try:
                self._speak_kokoro(sentences, out_path)
            except Exception as exc:  # noqa: BLE001
                log.error("Kokoro synthesis failed (%s); using espeak-ng", exc)
                self._kokoro_failed = True
                self.engine = "espeak-ng"
                self._espeak(spoken, out_path)
        else:
            self._espeak(spoken, out_path)

        if not out_path.exists() or out_path.stat().st_size < 1000:
            raise RuntimeError("narration synthesis produced an empty file")
        if cached != out_path:
            try:
                cached.write_bytes(out_path.read_bytes())
            except OSError:
                pass
        return wav_duration(out_path)

    def _sentence_audio(self, sentence: str) -> "np.ndarray":
        """One cached Kokoro take for a sentence, trimmed of dead air."""
        import soundfile as sf

        key = hashlib.sha256(
            f"s|{self.voice}|{self.speed}|{sentence}".encode("utf-8")
        ).hexdigest()[:24]
        cached = self.cache_dir / f"{key}.wav"
        if cached.exists() and cached.stat().st_size > 500:
            data, rate = sf.read(str(cached), dtype="float32")
            return data if data.ndim == 1 else data.mean(axis=1)
        samples, rate = self._kokoro.create(
            sentence, voice=self.voice, speed=self.speed, lang="en-us"
        )
        data = np.asarray(samples, dtype="float32")
        if data.ndim > 1:
            data = data.mean(axis=1)
        data = _trim(data, rate)
        sf.write(str(cached), data, rate, subtype="PCM_16")
        return data

    def _speak_kokoro(self, sentences: list[str], out_path: Path) -> None:
        import soundfile as sf

        pieces: list["np.ndarray"] = []
        rate = 24000
        for index, sentence in enumerate(sentences):
            data = self._sentence_audio(sentence)
            if index == 0:
                pieces.append(np.zeros(int(LEAD_IN * rate), dtype="float32"))
            pieces.append(data)
            if index < len(sentences) - 1:
                gap = PAUSE_SENTENCE + 0.06 * min(3, len(sentence) // 90)
                pieces.append(np.zeros(int(gap * rate), dtype="float32"))
        audio = np.concatenate(pieces)
        peak = float(np.max(np.abs(audio))) or 1.0
        if peak > 0.98:
            audio = audio * (0.98 / peak)
        sf.write(str(out_path), audio, rate, subtype="PCM_16")

    def _espeak(self, text: str, out_path: Path) -> None:
        cmd = [
            "espeak-ng", "-v", "en-us", "-s", str(int(165 * self.speed)),
            "-w", str(out_path), text,
        ]
        result = subprocess.run(cmd, capture_output=True, timeout=120)
        if result.returncode != 0:
            raise RuntimeError(f"espeak-ng failed: {result.stderr.decode()[:200]}")
