# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — core/db_sync.py
#  Lightweight database maintenance: removes leftover ``*.tmp`` files from
#  the cache folders so an interrupted write can never crash the app.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Temporary-file cleanup for the RAG data directory."""

from __future__ import annotations

import logging
from pathlib import Path

logger = logging.getLogger(__name__)


def sync_database(data_dir: Path) -> dict[str, int]:
    """Delete leftover ``*.tmp`` files from the cache directories.

    Only temporary files are touched; JSON caches and the vector database
    itself are never modified.

    Returns
    -------
    dict[str, int]
        ``{"tmp": <removed count>}`` for logging/reporting purposes.
    """
    stats = {"tmp": 0}

    for folder in (data_dir / "chunks", data_dir / "extracted-text"):
        if not folder.exists():
            continue
        for tmp_file in folder.glob("*.tmp"):
            try:
                tmp_file.unlink()
                stats["tmp"] += 1
            except OSError as exc:
                logger.warning("Could not remove temp file %s: %s", tmp_file, exc)

    return stats
