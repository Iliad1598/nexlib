# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — core/attachment_handler.py
#  Ingestion of text attachments into the current chat: validation, copy
#  into the chat folder, chunking, embedding and batched vector upsert.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Chat attachment processing (copy + embed + remove)."""

from __future__ import annotations

import logging
import shutil
from pathlib import Path

from config import load_config
from core.chunker import chunk_pages
from core.vector_store import VectorStore

logger = logging.getLogger(__name__)

#: Text file types accepted as chat attachments.
ALLOWED_EXTENSIONS = frozenset({
    ".txt", ".md", ".py", ".js", ".cs", ".cpp", ".c",
    ".asm", ".sh", ".ps1", ".json", ".xml", ".html",
    ".css", ".sql", ".log", ".yaml", ".yml", ".ini",
})

#: 100 MB safety limit for a single attachment.
MAX_SIZE_BYTES = 100 * 1024 * 1024


def _embed_chunks(vstore: VectorStore, chat_id: str, file_name: str, chunks: list[dict]) -> int:
    """Embed chunks with the batch API and upsert them; returns stored count.

    Delegates to ``VectorStore.get_embeddings`` (batch HTTP calls with
    keep-alive) and raises :class:`EmbeddingError` when the server cannot
    embed a batch, so an attachment never ends up half-indexed silently.
    """
    usable = [(i, chunk["text"]) for i, chunk in enumerate(chunks) if str(chunk["text"]).strip()]
    if not usable:
        return 0

    batch_size = max(1, int(getattr(vstore, "embed_batch", 32)))
    stored = 0

    for start in range(0, len(usable), batch_size):
        batch = usable[start:start + batch_size]
        print(
            f"   -> Progress: {min(start + batch_size, len(usable))}/{len(usable)} chunks...",
            end="", flush=True,
        )
        embeddings = vstore.get_embeddings([text for _i, text in batch])

        ids: list[str] = []
        documents: list[str] = []
        metadatas: list[dict] = []
        for (i, text), embedding in zip(batch, embeddings):
            ids.append(f"att_{chat_id}_{file_name}_{i:06d}")
            documents.append(text)
            metadatas.append({
                "source_type": "attachment",
                "chat_id": chat_id,
                "file_name": file_name,
                "page": 1,
            })
        vstore.collection.upsert(
            ids=ids, documents=documents, embeddings=embeddings, metadatas=metadatas,
        )
        stored += len(ids)

    print()
    return stored


def process_attachment(source_path: Path, chat_id: str, data_dir: Path, cfg: dict | None = None) -> dict:
    """Copy ``source_path`` into the chat folder and index its text.

    Returns a status dictionary understood by the GUI:
    ``{"status": "success"|"error", ...}``.
    """
    cfg = cfg or load_config()

    if source_path.suffix.lower() not in ALLOWED_EXTENSIONS:
        return {"status": "error", "reason": "unsupported_format"}

    try:
        if source_path.stat().st_size > MAX_SIZE_BYTES:
            return {"status": "error", "reason": "too_large"}
    except OSError as exc:
        return {"status": "error", "reason": f"stat_error: {exc}"}

    chat_att_dir = data_dir / "chats" / chat_id / "attachments"
    chat_att_dir.mkdir(parents=True, exist_ok=True)
    dest_path = chat_att_dir / source_path.name

    try:
        shutil.copy2(source_path, dest_path)
    except OSError as exc:
        return {"status": "error", "reason": f"copy_error: {exc}"}

    try:
        text = dest_path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return {"status": "error", "reason": f"read_error: {exc}"}

    if not text.strip():
        return {"status": "success", "chunks": 0, "message": "empty_file"}

    pages_data = [{"page": 1, "text": text}]
    chunks = chunk_pages(pages_data, cfg.get("chunk_size", 500), cfg.get("chunk_overlap", 50))

    try:
        vstore = VectorStore(data_dir)

        # Re-adding the same file replaces its previous vectors.
        vstore.delete_where({"$and": [{"chat_id": chat_id}, {"file_name": source_path.name}]})

        print(f"[INFO] Embedding attachment: {source_path.name} ({len(chunks)} chunks)...", flush=True)
        stored = _embed_chunks(vstore, chat_id, source_path.name, chunks)
        print(f"[SUCCESS] Attachment embedded: {source_path.name}", flush=True)
        return {"status": "success", "chunks": stored}

    except Exception as exc:
        logger.error("Attachment embedding failed: %s", exc)
        print(f"[ERROR] Attachment embedding failed: {exc}", flush=True)
        return {"status": "error", "reason": str(exc)}


def remove_attachment(chat_id: str, file_name: str, data_dir: Path) -> bool:
    """Delete an attachment's vectors and its stored copy."""
    try:
        vstore = VectorStore(data_dir)
        vstore.delete_where({"$and": [{"chat_id": chat_id}, {"file_name": file_name}]})

        file_path = data_dir / "chats" / chat_id / "attachments" / file_name
        file_path.unlink(missing_ok=True)
        return True
    except Exception as exc:
        logger.error("Failed to remove attachment '%s': %s", file_name, exc)
        print(f"[ERROR] Failed to remove attachment: {exc}", flush=True)
        return False
