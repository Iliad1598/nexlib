# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — core/retriever.py
#  Semantic search over the ChromaDB collection: embeds the user question
#  and returns the closest chunks, honoring the selected answer mode
#  (books only / chat attachments only / both).
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Vector retrieval for the Q&A pipeline."""

from __future__ import annotations

import logging
from pathlib import Path

from config import DEFAULTS, load_config
from core.vector_store import VectorStore

logger = logging.getLogger(__name__)


class Retriever:
    """Question-embedding based search over the vector store."""

    def __init__(self, data_dir: Path, cfg: dict | None = None):
        self.vstore = VectorStore(data_dir)
        cfg = cfg or load_config()
        self.top_k = int(cfg.get("top_k", DEFAULTS["top_k"]))
        self.embed_model = cfg.get("embedding_model", DEFAULTS["embedding_model"])

    @staticmethod
    def _build_where(mode: str, chat_id: str | None) -> dict:
        """Translate the answer mode into a ChromaDB metadata filter.

        ``books``        -> only indexed book chunks.
        ``attachments``  -> only the current chat's attachment chunks.
        ``both``         -> books plus the current chat's attachments.
        Any other mode (e.g. ``model``, which never searches) falls back to
        the books-only filter.
        """
        if mode == "attachments":
            if chat_id:
                return {"chat_id": chat_id}
            return {"source_type": "attachment"}

        if mode == "both" and chat_id:
            return {
                "$or": [
                    {"source_type": "book"},
                    {"chat_id": chat_id},
                ]
            }

        return {"source_type": "book"}

    def search(self, query: str, mode: str = "books", chat_id: str | None = None) -> list[dict]:
        """Return the top-k chunks most similar to ``query``.

        Returns ``[]`` when the embedding service or the database is
        unavailable; the caller shows a friendly error instead of crashing.
        """
        try:
            query_embedding = self.vstore.get_embedding(query)

            results = self.vstore.collection.query(
                query_embeddings=[query_embedding],
                n_results=max(1, self.top_k),
                where=self._build_where(mode, chat_id),
            )

            documents = (results.get("documents") or [[]])[0]
            metadatas = (results.get("metadatas") or [[]])[0]
            distances = (results.get("distances") or [[]])[0]

            chunks: list[dict] = []
            for i, document in enumerate(documents):
                meta = metadatas[i] if i < len(metadatas) else {}
                # Book chunks carry ``book_name``; attachment chunks carry ``file_name``.
                name = meta.get("book_name") or meta.get("file_name", "Unknown")
                chunks.append({
                    "text": document,
                    "book_name": name,
                    "page": meta.get("page", 0),
                    "distance": distances[i] if i < len(distances) else 0,
                })
            return chunks

        except Exception as exc:
            logger.error("Retrieval failed: %s", exc)
            print(f"[ERROR] Retrieval failed: {exc}", flush=True)
            return []
