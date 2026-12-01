# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — core/test_ollama.py
#  Standalone connectivity test for the local Ollama server: verifies the
#  configured embedding model and LLM respond correctly.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Quick Ollama connectivity test (embedding + chat)."""

from __future__ import annotations

import ollama

from config import DEFAULTS, load_config, ollama_base_url


def test_embedding(host: str, model: str) -> bool:
    """Verify the embedding model returns a vector; prints the result."""
    print(f"1. Testing embedding model ({model})...")
    try:
        result = ollama.Client(host=host).embeddings(model=model, prompt="test")
        print("   Success! Vector length:", len(result["embedding"]))
        return True
    except Exception as exc:
        print("   Failed:", exc)
        return False


def test_chat(host: str, model: str) -> bool:
    """Verify the LLM answers a simple prompt; prints the result."""
    print(f"2. Testing LLM model ({model})...")
    try:
        result = ollama.Client(host=host).chat(
            model=model,
            messages=[{"role": "user", "content": "Say Hello"}],
        )
        print("   Success! Response:", result["message"]["content"])
        return True
    except Exception as exc:
        print("   Failed:", exc)
        return False


def main() -> None:
    """Run both tests using the models configured in settings.json."""
    print("Testing Ollama connection...")
    cfg = load_config()
    host = ollama_base_url(cfg)
    test_embedding(host, cfg.get("embedding_model", DEFAULTS["embedding_model"]))
    test_chat(host, cfg.get("llm_model", DEFAULTS["llm_model"]))


if __name__ == "__main__":
    main()
