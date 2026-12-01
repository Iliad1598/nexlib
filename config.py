# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — config.py
#  Centralized application settings: load, validate, migrate and persist.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Centralized configuration management for nexlib.

Settings are stored as JSON in ``settings.json`` next to this module.
``load_config`` merges the stored values over :data:`DEFAULTS`, migrates
legacy model names and validates numeric fields, so every consumer can
rely on a complete and type-safe dictionary.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

#: Location of the persistent settings file (next to ``main.py``).
CONFIG_FILE: Path = Path(__file__).resolve().parent / "settings.json"

#: Legacy -> current model-name migrations applied transparently on load.
MODEL_MIGRATIONS: dict[str, str] = {
    "r4c3r/qwen2.5-coder-3b": "r4c3r/qwen2.5-coder-3b-heretic:latest",
}

#: Canonical default settings; also used as fallback for invalid values.
DEFAULTS: dict[str, Any] = {
    "library_path": str(Path.home() / "Books"),
    "data_folder_name": "RagData",
    # Deliberately empty: there is no one-size-fits-all chat model. The user
    # picks a model that fits their hardware (see README) and enters it in
    # the Settings tab or in settings.json.
    "llm_model": "",
    "embedding_model": "nomic-embed-text",
    "ollama_url": "http://localhost:11434",
    "language": "fa",
    "chunk_size": 500,
    "chunk_overlap": 50,
    "top_k": 5,
    "show_sources_default": False,
    "answer_mode": "books",
    "num_thread": 8,
    "embed_workers": 4,
    "embed_batch_size": 32,
}

#: Integer settings that are coerced and clamped after load.
_INT_SETTINGS: tuple[str, ...] = (
    "chunk_size", "chunk_overlap", "top_k", "num_thread", "embed_workers",
    "embed_batch_size",
)

#: Hard limits applied to numeric settings: ``(min, max)``.
_INT_BOUNDS: dict[str, tuple[int, int]] = {
    "chunk_size": (50, 100_000),
    "chunk_overlap": (0, 10_000),
    "top_k": (1, 100),
    "num_thread": (1, 128),
    "embed_workers": (1, 64),
    "embed_batch_size": (1, 512),
}


def _coerce_ints(cfg: dict[str, Any]) -> None:
    """Coerce integer settings in place and clamp them to sane bounds."""
    for key in _INT_SETTINGS:
        raw = cfg.get(key, DEFAULTS[key])
        try:
            value = int(raw)
        except (TypeError, ValueError):
            logger.warning("Invalid value for '%s': %r - falling back to default.", key, raw)
            value = int(DEFAULTS[key])
        low, high = _INT_BOUNDS.get(key, (1, 10 ** 9))
        cfg[key] = max(low, min(value, high))

    # ``chunk_overlap`` must stay strictly smaller than ``chunk_size``.
    cfg["chunk_overlap"] = max(0, min(cfg["chunk_overlap"], cfg["chunk_size"] - 1))


def _migrate_legacy_values(cfg: dict[str, Any]) -> None:
    """Transparently migrate deprecated setting values."""
    legacy = cfg.get("llm_model")
    if legacy in MODEL_MIGRATIONS:
        logger.info("Migrating legacy model name '%s' -> '%s'.", legacy, MODEL_MIGRATIONS[legacy])
        cfg["llm_model"] = MODEL_MIGRATIONS[legacy]


def load_config() -> dict[str, Any]:
    """Load settings from disk, merged over :data:`DEFAULTS`.

    A missing or corrupted settings file is never fatal: the defaults are
    used and the problem is logged instead.
    """
    cfg: dict[str, Any] = dict(DEFAULTS)
    if CONFIG_FILE.exists():
        try:
            with CONFIG_FILE.open("r", encoding="utf-8") as fp:
                stored = json.load(fp)
            if isinstance(stored, dict):
                cfg.update(stored)
            else:
                logger.warning("settings.json does not contain an object; using defaults.")
        except (json.JSONDecodeError, OSError) as exc:
            logger.warning("Could not read settings.json (%s); using defaults.", exc)

    _migrate_legacy_values(cfg)
    _coerce_ints(cfg)
    return cfg


def save_config(cfg: dict[str, Any]) -> None:
    """Atomically persist ``cfg`` to ``settings.json``.

    The file is written to a temporary sibling first and then renamed, so a
    crash mid-write can never leave a truncated settings file behind.
    """
    try:
        fd, tmp_name = tempfile.mkstemp(
            dir=str(CONFIG_FILE.parent), prefix=".settings-", suffix=".tmp",
        )
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            json.dump(cfg, fp, ensure_ascii=False, indent=2)
        os.replace(tmp_name, CONFIG_FILE)
    except OSError as exc:
        logger.error("Failed to save settings: %s", exc)


def data_path(cfg: dict[str, Any]) -> Path:
    """Return the RAG data directory stored next to the library."""
    library = Path(str(cfg.get("library_path") or DEFAULTS["library_path"])).expanduser()
    return library / cfg.get("data_folder_name", DEFAULTS["data_folder_name"])


def ollama_base_url(cfg: dict[str, Any]) -> str:
    """Return the normalized Ollama server base URL (no trailing slash)."""
    url = str(cfg.get("ollama_url") or DEFAULTS["ollama_url"]).strip().rstrip("/")
    return url or str(DEFAULTS["ollama_url"])
