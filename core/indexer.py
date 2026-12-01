# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — core/indexer.py
#  Full indexing pipeline for a single book: PDF extraction (with text and
#  chunk caches), chunking and embedding into ChromaDB, tracked by a
#  ``.done`` marker so finished books are never processed twice.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Per-book indexing pipeline (extract -> chunk -> embed)."""

from __future__ import annotations

import json
import logging
import os
import traceback
from pathlib import Path

from core.chunker import chunk_pages
from core.extractor import extract_pdf_text
from core.pdf_scanner import Book, safe_file_stem
from core.vector_store import EmbeddingError, VectorStore

logger = logging.getLogger(__name__)


def _atomic_write_json(path: Path, payload) -> None:
    """Write JSON atomically: temp file first, then atomic rename."""
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as fp:
        json.dump(payload, fp, ensure_ascii=False, indent=2)
    os.replace(tmp_path, path)


def _read_json(path: Path):
    with path.open("r", encoding="utf-8") as fp:
        return json.load(fp)


def process_book(
    book: Book,
    data_dir: Path,
    chunk_size: int,
    chunk_overlap: int,
    progress_cb=None,
) -> dict:
    """Index one book end-to-end.

    Uses three on-disk artifacts per book inside ``data_dir``:
    ``extracted-text/<stem>.json`` (page text), ``chunks/<stem>.json``
    (chunk cache) and ``chunks/<stem>.done`` (success marker). Corrupted
    caches are detected and rebuilt automatically.

    ``progress_cb(done, total)`` is forwarded to the embedding step so the
    GUI can show fine-grained progress inside a large book.

    Returns ``{"status": "success"|"error", "chunks": int, "reason": str?}``.
    A ``reason`` of ``"embedding_server"`` means the Ollama embedding server
    was unreachable / the model missing — the caller should abort the whole
    indexing run instead of trying the remaining books.
    """
    # The RAG data folder always lives inside the selected library path and
    # is created on demand, so a fresh library works without manual setup.
    data_dir.mkdir(parents=True, exist_ok=True)

    extracted_dir = data_dir / "extracted-text"
    chunks_dir = data_dir / "chunks"
    extracted_dir.mkdir(parents=True, exist_ok=True)
    chunks_dir.mkdir(parents=True, exist_ok=True)

    stem = safe_file_stem(book.category, book.name)
    txt_path = extracted_dir / f"{stem}.json"
    chunks_path = chunks_dir / f"{stem}.json"
    done_path = chunks_dir / f"{stem}.done"

    try:
        if done_path.exists():
            print(f"[INFO] Already indexed: {book.name}", flush=True)
            return {"status": "success", "chunks": 0}

        chunks = None
        if chunks_path.exists():
            try:
                chunks = _read_json(chunks_path)
                print(f"[INFO] Loading cached chunks for: {book.name}", flush=True)
            except Exception as exc:
                logger.warning("Corrupt chunk cache for '%s' (%s) - rebuilding.", book.name, exc)
                chunks = None

        if chunks is None:
            # Reuse the extracted-text cache when present; otherwise extract.
            pages_data = None
            if txt_path.exists():
                try:
                    pages_data = _read_json(txt_path)
                    print(f"[INFO] Loaded cached extracted text for: {book.name}", flush=True)
                except Exception as exc:
                    logger.warning("Corrupt text cache for '%s' (%s) - re-extracting.", book.name, exc)
                    pages_data = None

            if not pages_data:
                print(f"[STEP 1] Extracting PDF: {book.name}", flush=True)
                pages_data = extract_pdf_text(book.path, has_text=book.has_text)
                if not pages_data:
                    return {"status": "error", "reason": "no_text", "chunks": 0}
                _atomic_write_json(txt_path, pages_data)

            print("[STEP 2] Chunking text...", flush=True)
            chunks = chunk_pages(pages_data, chunk_size, chunk_overlap)
            _atomic_write_json(chunks_path, chunks)

        print("[STEP 3] Embedding and saving to ChromaDB...", flush=True)
        vstore = VectorStore(data_dir)
        stored = vstore.add_chunks(book.name, book.category, chunks, progress_cb=progress_cb)

        # The success marker is written ONLY when every usable chunk was
        # really stored. A previous release marked the book done even when
        # all chunks had been skipped due to a dead embedding server, which
        # silently produced "indexed" books with zero searchable vectors.
        usable = sum(1 for chunk in chunks if str(chunk.get("text", "")).strip())
        if usable == 0:
            return {"status": "error", "reason": "no_text", "chunks": 0}
        if stored < usable:
            logger.error(
                "Incomplete store for '%s': %d/%d chunks stored; .done marker NOT written.",
                book.name, stored, usable,
            )
            return {"status": "error", "reason": "incomplete_store", "chunks": stored}

        done_path.touch()

        print(f"\n[SUCCESS] Finished: {book.name}", flush=True)
        return {"status": "success", "chunks": stored}

    except EmbeddingError as exc:
        # Fail fast and tell the caller WHY: a dead Ollama server must stop
        # the whole indexing run instead of being retried per chunk.
        logger.error("Embedding server failure while indexing '%s': %s", book.name, exc)
        print(f"\n[ABORTED] {book.name}: embedding server not usable ({exc})", flush=True)
        return {"status": "error", "reason": "embedding_server", "chunks": 0}

    except Exception as exc:
        print(f"\n[FATAL ERROR] Exception in {book.name}:", flush=True)
        traceback.print_exc()
        return {"status": "error", "reason": str(exc), "chunks": 0}
