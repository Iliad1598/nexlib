# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — core/logging_setup.py
#  Centralized logging configuration: a console handler plus a rotating
#  file handler, shared by the GUI and every command-line tool.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Centralized logging configuration for nexlib."""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

#: Log files live in ``<project root>/logs`` (next to ``main.py``).
LOG_DIR: Path = Path(__file__).resolve().parent.parent / "logs"

_LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


def setup_logging(level: int = logging.INFO, log_to_file: bool = True) -> None:
    """Configure the root logger exactly once for the whole application.

    Adds a console handler and (optionally) a rotating file handler of
    1 MB per file with three backups. Calling it multiple times is safe.
    """
    root = logging.getLogger()
    if root.handlers:  # Already configured - do not duplicate handlers.
        return

    root.setLevel(level)

    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter(_LOG_FORMAT, datefmt="%H:%M:%S"))
    root.addHandler(console)

    if log_to_file:
        try:
            LOG_DIR.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                LOG_DIR / "nexlib.log",
                maxBytes=1_000_000,
                backupCount=3,
                encoding="utf-8",
            )
            file_handler.setFormatter(logging.Formatter(_LOG_FORMAT))
            root.addHandler(file_handler)
        except OSError as exc:
            logging.getLogger(__name__).warning("File logging disabled: %s", exc)
