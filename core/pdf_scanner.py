# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — core/pdf_scanner.py
#  Library scanner: discovers PDF books, classifies them into categories and
#  detects whether they contain a selectable text layer (vs. scan-only).
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""PDF library scanning utilities."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import pymupdf as fitz

fitz.TOOLS.mupdf_display_errors(False)

logger = logging.getLogger(__name__)


@dataclass
class Book:
    """A single PDF book discovered inside the library."""

    path: Path
    name: str
    category: str
    size_mb: float
    has_text: bool = True

    def relative_name(self, root: Path) -> str:
        """Return the book path relative to the library root."""
        return str(self.path.relative_to(root))


def safe_file_stem(category: str, name: str) -> str:
    """Build the cache file stem shared by indexer, manager and recovery.

    NOTE: the transformation must stay byte-for-byte identical to the one
    used by previous releases, otherwise existing on-disk caches (chunks,
    extracted text, ``.done`` markers) would no longer be recognized.
    """
    return f"{category}_{name}".replace(" ", "_").replace(".", "_")


def get_category(pdf_path: Path, library_root: Path) -> str:
    """Derive the category of a PDF from its folder layout.

    The category is the name of the folder the book sits in, relative to
    the library root — so ``<root>/<cat>/<book>.pdf`` AND deeply nested
    ``<root>/<cat>/<sub>/<book>.pdf`` both map to ``cat``. PDFs directly
    inside the root (or outside it) fall back to the first folder /
    "Uncategorized".
    """
    try:
        rel = pdf_path.relative_to(library_root)
    except ValueError:
        return "Uncategorized"

    parts = rel.parts
    if len(parts) >= 2:
        # Immediate parent folder: works for every nesting depth, including
        # books selected two levels below the chosen root.
        return parts[-2]
    if parts:
        return parts[0]
    return "Uncategorized"


def check_has_text(pdf_path: Path) -> bool:
    """Quickly decide whether a PDF has a selectable text layer.

    Only the first two pages are inspected; a PDF where none of them
    carries meaningful text is treated as scan-only (needs OCR).
    """
    try:
        with fitz.open(str(pdf_path)) as doc:
            for page_index in range(min(2, len(doc))):
                if len(doc[page_index].get_text().strip()) > 20:
                    return True
            return False
    except Exception:
        logger.debug("Could not inspect text layer of %s", pdf_path, exc_info=True)
        return False


def scan_library(library_root: str | Path, data_folder_name: str = "RagData") -> list[Book]:
    """Recursively discover PDF books under ``library_root``.

    The RAG data folder itself and temporary Office lock files (``~$``)
    are excluded. Results are sorted by category, then book name.
    """
    root = Path(library_root)
    if not root.exists():
        return []

    books: list[Book] = []
    for pdf in root.rglob("*.pdf"):
        # rglob is case-insensitive on Windows; keep the suffix check for
        # case-sensitive filesystems and skip the data folder entirely.
        if data_folder_name in pdf.parts or pdf.name.startswith("~$"):
            continue
        if pdf.suffix.lower() != ".pdf":
            continue

        try:
            size_mb = pdf.stat().st_size / (1024 * 1024)
        except OSError:
            size_mb = 0.0

        books.append(Book(
            path=pdf,
            name=pdf.stem,
            category=get_category(pdf, root),
            size_mb=round(size_mb, 2),
            has_text=check_has_text(pdf),
        ))

    books.sort(key=lambda b: (b.category.lower(), b.name.lower()))
    return books


def list_categories(books: Iterable[Book]) -> list[str]:
    """Return the sorted set of categories found in ``books``."""
    return sorted({b.category for b in books})
