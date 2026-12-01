# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — core/llm.py
#  Answer generation through the local Ollama server: builds the system and
#  user prompts from the retrieval context (and optional online results)
#  and talks to the configured model with long timeouts.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Ollama LLM answer generation."""

from __future__ import annotations

import logging

import ollama

from config import DEFAULTS, load_config, ollama_base_url
from core.web_search import get_online_context

logger = logging.getLogger(__name__)

#: Per-mode instruction injected as the system prompt.
_SYSTEM_PROMPTS: dict[str, str] = {
    "books": "You are a helpful assistant. Answer the question USING ONLY the provided local context.",
    "model": "You are a helpful assistant. Answer the question using your general knowledge.",
    "both": "You are a helpful assistant. Use the provided local context and/or online context if relevant.",
}

_WEB_SUFFIX = (
    " You also have access to real-time online search results (CVE and MITRE)."
    " Incorporate them if useful."
)
_LANG_SUFFIX = " Answer in the same language as the question."

#: Hard cap on the injected local context, so huge retrievals cannot blow
#: up the model's context window (the most relevant chunks come first).
MAX_CONTEXT_CHARS = 24_000


def _build_context(context_chunks: list[dict], mode: str) -> str:
    """Render the retrieved chunks as numbered source blocks."""
    if not context_chunks or mode not in ("books", "both"):
        return ""

    blocks: list[str] = []
    total_chars = 0

    for i, chunk in enumerate(context_chunks, start=1):
        block = f"[Source {i}: {chunk['book_name']}, Page {chunk['page']}]\n{chunk['text']}\n\n"
        total_chars += len(block)
        if total_chars > MAX_CONTEXT_CHARS:
            logger.info("Context truncated at %d of %d source blocks.", i - 1, len(context_chunks))
            break
        blocks.append(block)

    if not blocks:
        return ""

    return "--- Context from local books ---\n" + "".join(blocks)


def generate_response(
    question: str,
    context_chunks: list[dict],
    mode: str = "books",
    use_web: bool = False,
    cfg: dict | None = None,
) -> str:
    """Generate an answer for ``question`` with the configured Ollama model.

    Parameters
    ----------
    question:
        The raw user question.
    context_chunks:
        Chunks retrieved from the vector store (may be empty).
    mode:
        ``"books"``, ``"model"`` or ``"both"`` answer-source mode.
    use_web:
        When ``True`` online CVE/MITRE context is appended.
    cfg:
        Optional pre-loaded settings dictionary (avoids re-reading the
        settings file on every question).

    Returns
    -------
    str
        The model answer, or an error message describing the failure so
        the GUI can display it inside the chat.
    """
    cfg = cfg or load_config()
    model = str(cfg.get("llm_model") or "").strip()
    if not model:
        # No chat model configured (this is the shipped default): return a
        # clear instruction instead of a cryptic Ollama 400 error.
        logger.info("generate_response called with no llm_model configured.")
        return (
            "No chat model is configured yet. Open Settings and enter the name "
            "of a model you have pulled with Ollama ('ollama pull <model>' - "
            "pick one that fits your hardware), then ask again."
        )
    num_thread = int(cfg.get("num_thread", DEFAULTS["num_thread"]))
    host = ollama_base_url(cfg)

    context_text = _build_context(context_chunks, mode)
    online_text = get_online_context(question) if use_web else ""

    system_prompt = _SYSTEM_PROMPTS.get(mode, _SYSTEM_PROMPTS["both"])
    if use_web:
        system_prompt += _WEB_SUFFIX
    system_prompt += _LANG_SUFFIX

    sections = [part for part in (context_text, online_text) if part]
    user_prompt = "\n\n".join([*sections, f"Question: {question}"])

    try:
        client = ollama.Client(host=host, timeout=600.0)
        response = client.chat(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            options={
                "temperature": 0.2,
                "num_thread": num_thread,
            },
            keep_alive="1h",  # Keep the model warm in RAM between questions.
        )
        return response["message"]["content"]

    except Exception as exc:
        logger.error("LLM generation failed: %s", exc)
        print(f"[ERROR] LLM generation failed: {exc}", flush=True)
        text = str(exc)
        if (
            "Connection refused" in text
            or "Failed to establish" in text
            or "Max retries" in text
        ):
            return (
                f"Ollama server is not reachable at {host}. "
                "Start Ollama first (run: ollama serve), then ask again."
            )
        return f"Error communicating with Ollama: {exc}"
