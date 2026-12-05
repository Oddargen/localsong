"""Optional local LLM for the Lyrics Studio.

Uses llama.cpp through `llama-cpp-python` with a GGUF file the user points at.
There is no other path to lyric generation: no cloud API, no bundled model. When
nothing is configured the studio still works for writing and editing lyrics by
hand, which is the primary workflow.
"""

from __future__ import annotations

import logging
import re
import threading
from pathlib import Path

from .config import CONFIG

logger = logging.getLogger(__name__)

STRUCTURES = {
    "standard": ["Intro", "Verse 1", "Pre-Chorus", "Chorus", "Verse 2", "Bridge", "Final Chorus", "Outro"],
    "short": ["Verse 1", "Chorus", "Verse 2", "Chorus", "Outro"],
    "pop": ["Intro", "Verse 1", "Chorus", "Verse 2", "Chorus", "Bridge", "Final Chorus"],
    "rap": ["Intro", "Verse 1", "Hook", "Verse 2", "Hook", "Verse 3", "Hook", "Outro"],
    "ballad": ["Verse 1", "Pre-Chorus", "Chorus", "Verse 2", "Pre-Chorus", "Chorus", "Bridge", "Final Chorus"],
}

LANGUAGE_NAMES = {
    "en": "English",
    "es": "Spanish",
    "fr": "French",
    "de": "German",
    "it": "Italian",
    "pt": "Portuguese",
    "ja": "Japanese",
    "ko": "Korean",
    "zh": "Chinese",
    "hi": "Hindi",
    "ar": "Arabic",
    "ru": "Russian",
    "bn": "Bengali",
}

_lock = threading.Lock()
_llm = None
_llm_signature: tuple[str, int] | None = None


def _configured_model() -> str:
    if CONFIG.llm_model:
        return CONFIG.llm_model
    return ""


def status(model_path: str | None = None, threads: int = 0) -> dict:
    import importlib.util

    runtime = importlib.util.find_spec("llama_cpp") is not None
    path = model_path or _configured_model()
    exists = bool(path) and Path(path).is_file()
    message = ""
    if not runtime:
        message = (
            "llama-cpp-python is not installed. Run "
            "`python tools/install_backend.py --backend llm` to enable lyric generation."
        )
    elif not exists:
        message = "Point Settings -> Lyrics model at a .gguf file to enable lyric generation."
    else:
        message = "Ready."
    return {
        "runtime_installed": runtime,
        "model_path": path,
        "model_exists": exists,
        "ready": runtime and exists,
        "message": message,
    }


def _load(model_path: str, threads: int):
    global _llm, _llm_signature

    signature = (model_path, threads)
    with _lock:
        if _llm is not None and _llm_signature == signature:
            return _llm
        import importlib.util

        if importlib.util.find_spec("llama_cpp") is None:
            raise RuntimeError(
                "llama-cpp-python is not installed, so LocalSong cannot generate lyrics. "
                "You can still write lyrics by hand."
            )
        path = Path(model_path)
        if not path.is_file():
            raise RuntimeError(f"LLM file not found: {path}")

        from llama_cpp import Llama  # noqa: PLC0415

        logger.info("Loading local LLM %s", path.name)
        _llm = Llama(
            model_path=str(path),
            n_ctx=4096,
            n_threads=max(1, threads or 0) or None,
            verbose=False,
            logits_all=False,
        )
        _llm_signature = signature
        return _llm


def _prompt(topic: str, language: str, genres: list[str], moods: list[str], structure: list[str], explicit: bool) -> str:
    language_name = LANGUAGE_NAMES.get(language, language)
    style = ", ".join(genres) if genres else "contemporary"
    mood = ", ".join(moods) if moods else "expressive"
    sections = ", ".join(f"[{section}]" for section in structure)
    lines = [
        "You are a professional songwriter. Write original song lyrics.",
        f"Topic: {topic}",
        f"Language: {language_name}",
        f"Style: {style}",
        f"Mood: {mood}",
        f"Use exactly these section headings, each on its own line: {sections}",
        "Rules: 4-8 lines per section, singable phrasing, no explanations, no titles,",
        "no markdown, no notes. Output only the lyrics.",
        "Keep the language the same throughout.",
        "" if explicit else "Avoid explicit language, slurs and graphic content.",
        "LYRICS:",
    ]
    return "\n".join(line for line in lines if line is not None)


def generate(
    *,
    topic: str,
    language: str = "en",
    genres: list[str] | None = None,
    moods: list[str] | None = None,
    structure: str = "standard",
    explicit: bool = False,
    max_tokens: int = 600,
    model_path: str | None = None,
    threads: int = 0,
) -> str:
    resolved_model = model_path or _configured_model()
    if not resolved_model:
        state = status()
        raise RuntimeError(state["message"])

    sections = STRUCTURES.get(structure, STRUCTURES["standard"])
    prompt = _prompt(topic, language, genres or [], moods or [], sections, explicit)
    llm = _load(resolved_model, threads)

    result = llm(
        prompt,
        max_tokens=max_tokens,
        temperature=0.9,
        top_p=0.95,
        repeat_penalty=1.08,
        stop=["</s>", "[End]", "\n\n\n\n", "User:", "Assistant:"],
    )
    text = (result.get("choices") or [{}])[0].get("text", "")
    return _clean(text, sections)


def _clean(text: str, sections: list[str]) -> str:
    text = text.replace("\r\n", "\n").strip()
    text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
    text = text.replace("```", "")
    # Drop model chatter before the first real section heading.
    lower = text.lower()
    positions = [lower.find(f"[{section.lower()}]") for section in sections]
    positions = [pos for pos in positions if pos >= 0]
    if positions:
        text = text[min(positions):]
    # Normalise headings the model may have written without brackets.
    for section in sections:
        text = re.sub(
            rf"(?im)^{re.escape(section)}\s*:?\s*$",
            f"[{section}]",
            text,
        )
    lines = [line.rstrip() for line in text.splitlines()]
    cleaned: list[str] = []
    for line in lines:
        if line.strip().startswith(("Note:", "Explanation:", "Title:")):
            continue
        cleaned.append(line)
    result = "\n".join(cleaned).strip()
    return re.sub(r"\n{3,}", "\n\n", result)
