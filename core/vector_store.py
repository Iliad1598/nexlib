# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — core/vector_store.py
#  ChromaDB vector store wrapper: thread-safe singleton client, batched
#  Ollama embeddings over HTTP (``/api/embed`` with keep-alive, legacy
#  fallback), a server health-check helper and batched idempotent ``upsert``
#  writes with fail-fast semantics.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""ChromaDB vector store with Ollama-backed embeddings."""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from pathlib import Path

import chromadb
import requests
from chromadb.config import Settings

from config import DEFAULTS, load_config, ollama_base_url

logger = logging.getLogger(__name__)

#: Seconds allowed for establishing a connection to the Ollama server.
_CONNECT_TIMEOUT = 5

#: Seconds allowed for one embedding HTTP request. Large batches and the
#: first model load are slow by nature, so the read timeout stays generous.
_READ_TIMEOUT = 300


class EmbeddingError(RuntimeError):
    """Raised when the embedding server cannot produce a vector."""


def check_ollama(base_url: str, embedding_model: str, timeout: float = 4.0) -> tuple[str, str]:
    """Verify the Ollama server and the embedding model availability.

    Returns ``(status, detail)`` where ``status`` is one of:

    - ``"ok"\u0060\u0060            — server reachable and the model is installed;
    - ``"server_down"\u0060\u0060   — server unreachable (Ollama not running / wrong URL);
    - ``"model_missing"\u0060\u0060 — server reachable but the model is not installed.

    ``detail`` carries the error text for ``server_down`` and the
    comma-separated list of installed models otherwise, so callers can show
    an actionable message.
    """
    base = str(base_url).rstrip("/")

    try:
        requests.get(f"{base}/api/version", timeout=timeout)
    except requests.exceptions.RequestException as exc:
        return "server_down", str(exc)

    try:
        response = requests.get(f"{base}/api/tags", timeout=timeout)
        response.raise_for_status()
        names = [m.get("name", "") for m in response.json().get("models", [])]
    except requests.exceptions.RequestException as exc:
        return "server_down", str(exc)

    wanted = str(embedding_model).strip()
    wanted_norm = wanted[:-len(":latest")] if wanted.endswith(":latest") else wanted
    for name in names:
        name_norm = name[:-len(":latest")] if name.endswith(":latest") else name
        if name == wanted or name_norm == wanted_norm:
            return "ok", ",".join(names)

    return "model_missing", ",".join(names)


def _sanitize_text(raw_text: str) -> str:
    """Strip NUL bytes and invalid UTF-8 sequences that crash ChromaDB."""
    return raw_text.encode("utf-8", errors="ignore").decode("utf-8").replace("\x00", " ")


class VectorStore:
    """Singleton ChromaDB collection with Ollama embedding helpers.

    One instance is created per resolved ``data_dir`` and shared across
    threads (guarded by a lock, since indexing and the Q&A tab both touch
    the store concurrently).
    """

    #: Number of chunks written per ``collection.upsert`` call.
    BATCH_SIZE = 16

    #: Number of chunks embedded per HTTP request (Ollama batch endpoint).
    EMBED_BATCH_SIZE = 32

    #: How many times a *transient* embedding failure is retried. Hard
    #: connection failures never retry (see :meth:`get_embeddings`).
    EMBED_ATTEMPTS = 2

    #: Ollama keep-alive so the embedding model stays loaded between calls
    #: instead of being reloaded for every request (big real-world speedup).
    EMBED_KEEP_ALIVE = "30m"

    _instances: dict[str, "VectorStore"] = {}
    _instances_lock = threading.Lock()

    def __new__(cls, data_dir: Path):
        key = str(Path(data_dir).resolve())
        with cls._instances_lock:
            if key not in cls._instances:
                instance = super().__new__(cls)
                instance._initialize(Path(data_dir))
                cls._instances[key] = instance
        return cls._instances[key]

    # ------------------------------------------------------------------ #
    #  Initialization                                                     #
    # ------------------------------------------------------------------ #
    def _initialize(self, data_dir: Path) -> None:
        self.db_path = data_dir / "chroma_db"
        self.db_path.mkdir(parents=True, exist_ok=True)

        # Anonymized telemetry is disabled: it produced slow posthog timeouts
        # and console noise during indexing for no local benefit.
        self.client = chromadb.PersistentClient(
            path=str(self.db_path),
            settings=Settings(anonymized_telemetry=False),
        )
        self.collection = self.client.get_or_create_collection(
            name="library_books",
            metadata={"hnsw:space": "cosine"},
        )

        cfg = load_config()
        self.embed_model = cfg.get("embedding_model", DEFAULTS["embedding_model"])
        self.ollama_base = ollama_base_url(cfg)
        try:
            self.embed_batch = max(1, min(int(cfg.get("embed_batch_size", self.EMBED_BATCH_SIZE)), 512))
        except (TypeError, ValueError):
            self.embed_batch = self.EMBED_BATCH_SIZE

    # ------------------------------------------------------------------ #
    #  Embeddings                                                         #
    # ------------------------------------------------------------------ #
    def get_embeddings(self, texts: list[str]) -> list[list[float]]:
        """Return embedding vectors for ``texts`` in as few HTTP calls as possible.

        Uses the batch endpoint ``/api/embed`` (Ollama >= 0.2.6) with
        ``keep_alive``; servers that do not implement it (HTTP 404 for the
        endpoint) transparently fall back to the legacy single-prompt
        ``/api/embeddings`` endpoint. The plain ``requests`` call is used on
        purpose: the ``ollama`` Python client has crashed intermittently on
        Windows.

        Failure policy (deliberate):

        - connection refused / DNS failure → immediate :class:`EmbeddingError`.
          The server is down; retrying hundreds of chunks would only waste
          minutes and hide the real problem from the user.
        - read timeout / HTTP 5xx → one retry (transient hiccups), then
          :class:`EmbeddingError`.
        - HTTP 404 with "model not found" → :class:`EmbeddingError` carrying
          the exact ``ollama pull`` command the user must run.
        """
        if not texts:
            return []

        last_error: Exception | None = None

        for attempt in range(1, self.EMBED_ATTEMPTS + 1):
            try:
                response = requests.post(
                    f"{self.ollama_base}/api/embed",
                    json={
                        "model": self.embed_model,
                        "input": texts,
                        "keep_alive": self.EMBED_KEEP_ALIVE,
                    },
                    timeout=(_CONNECT_TIMEOUT, _READ_TIMEOUT),
                )
                if response.status_code == 404:
                    # Either the endpoint or the model is missing on an older
                    # server; _embed_legacy tells the two cases apart.
                    return self._embed_legacy(texts)
                response.raise_for_status()
                embeddings = response.json().get("embeddings")
                if not isinstance(embeddings, list) or len(embeddings) != len(texts):
                    raise ValueError("embedding server returned an unexpected payload")
                return embeddings
            except requests.exceptions.ConnectionError as exc:
                # Hard failure: server unreachable. Never retry this.
                raise EmbeddingError(
                    f"embedding server '{self.ollama_base}' is not reachable "
                    f"(is Ollama running?): {exc}"
                ) from exc
            except EmbeddingError:
                raise
            except Exception as exc:  # transient: timeout, 5xx, bad payload
                last_error = exc
                logger.warning(
                    "Embedding batch attempt %d/%d failed: %s", attempt, self.EMBED_ATTEMPTS, exc,
                )
                time.sleep(1.0)

        raise EmbeddingError(f"embedding server '{self.ollama_base}' failed: {last_error}")

    def get_embedding(self, text: str) -> list[float]:
        """Return a single embedding vector (delegates to the batch call)."""
        return self.get_embeddings([text])[0]

    def _embed_legacy(self, texts: list[str]) -> list[list[float]]:
        """Embed one prompt per request via the legacy ``/api/embeddings``."""
        vectors: list[list[float]] = []
        for text in texts:
            try:
                response = requests.post(
                    f"{self.ollama_base}/api/embeddings",
                    json={
                        "model": self.embed_model,
                        "prompt": text,
                        "keep_alive": self.EMBED_KEEP_ALIVE,
                    },
                    timeout=(_CONNECT_TIMEOUT, _READ_TIMEOUT),
                )
            except requests.exceptions.ConnectionError as exc:
                raise EmbeddingError(
                    f"embedding server '{self.ollama_base}' is not reachable "
                    f"(is Ollama running?): {exc}"
                ) from exc

            if response.status_code == 404:
                raise EmbeddingError(
                    f"model '{self.embed_model}' was not found on '{self.ollama_base}'. "
                    f"Install it with:  ollama pull {self.embed_model}"
                )
            response.raise_for_status()
            vectors.append(response.json()["embedding"])
        return vectors

    # ------------------------------------------------------------------ #
    #  Writes                                                             #
    # ------------------------------------------------------------------ #
    def add_chunks(
        self,
        book_name: str,
        category: str,
        chunks: list[dict],
        progress_cb=None,
    ) -> int:
        """Embed and upsert ``chunks`` for one book.

        Texts are embedded with the batch API (:attr:`EMBED_BATCH_SIZE`
        chunks per HTTP call) and written to ChromaDB in :attr:`BATCH_SIZE`
        sized upserts. ``progress_cb(done, total)`` runs after every embedded
        batch so the GUI can show fine-grained progress.

        Fails fast: if the embedding server cannot serve a batch, a
        :class:`EmbeddingError` is raised and the caller aborts the book.
        Silently skipping chunks would produce a half-indexed book that
        looks finished — worse than a visible, immediate error.
        """
        if not chunks:
            return 0

        usable: list[tuple[int, str]] = []
        for idx, chunk in enumerate(chunks):
            clean_text = _sanitize_text(chunk["text"])
            if clean_text.strip():
                usable.append((idx, clean_text))

        if not usable:
            return 0

        total = len(usable)
        print(f"[VSTORE] Embedding {total} chunks for '{book_name}' ...", flush=True)

        book_hash = hashlib.md5(book_name.encode("utf-8")).hexdigest()
        stored = 0
        pending: list[tuple[str, str, dict, list[float]]] = []

        done = 0
        for start in range(0, total, self.embed_batch):
            batch = usable[start:start + self.embed_batch]
            embeddings = self.get_embeddings([text for _idx, text in batch])

            for (idx, text), embedding in zip(batch, embeddings):
                pending.append((
                    f"book_{book_hash}_{idx:06d}",
                    text,
                    {
                        "book_name": book_name,
                        "category": category,
                        "page": chunks[idx]["page"],
                        "source_type": "book",
                    },
                    embedding,
                ))
                if len(pending) >= self.BATCH_SIZE:
                    stored += self._upsert_batch(pending)
                    pending.clear()

            done = min(start + self.embed_batch, total)
            print(f"\r   -> Chunks {done} / {total} ...", end="", flush=True)
            if progress_cb is not None:
                try:
                    progress_cb(done, total)
                except Exception:  # a GUI callback must never break indexing
                    logger.debug("progress callback failed", exc_info=True)

        if pending:
            stored += self._upsert_batch(pending)

        print(f"\n[VSTORE] Finished: {stored}/{total} chunks stored.", flush=True)
        return stored

    def _upsert_batch(self, batch: list[tuple[str, str, dict, list[float]]]) -> int:
        """Upsert one batch, falling back to single writes on failure."""
        ids = [rec[0] for rec in batch]
        documents = [rec[1] for rec in batch]
        metadatas = [rec[2] for rec in batch]
        embeddings = [rec[3] for rec in batch]

        try:
            self.collection.upsert(
                ids=ids, documents=documents, embeddings=embeddings, metadatas=metadatas,
            )
            return len(batch)
        except Exception as exc:
            logger.warning("Batch upsert failed (%s); retrying chunks one by one.", exc)

        stored = 0
        for rec_id, doc, meta, emb in batch:
            try:
                self.collection.upsert(
                    ids=[rec_id], documents=[doc], embeddings=[emb], metadatas=[meta],
                )
                stored += 1
            except Exception as chunk_exc:
                logger.error("Upsert failed for %s: %s", rec_id, chunk_exc)
        return stored

    # ------------------------------------------------------------------ #
    #  Maintenance helpers                                                #
    # ------------------------------------------------------------------ #
    def delete_where(self, where: dict) -> None:
        """Delete all entries matching ``where``; failures are logged only."""
        try:
            self.collection.delete(where=where)
        except Exception as exc:
            logger.warning("Vector delete with where=%s failed: %s", where, exc)

    def count(self) -> int:
        """Return the number of vectors stored in the collection."""
        try:
            return self.collection.count()
        except Exception as exc:
            logger.error("Could not count collection: %s", exc)
            return 0
