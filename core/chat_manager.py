# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — core/chat_manager.py
#  File-based chat persistence: chat folders with metadata, message history
#  and attachments, protected by atomic JSON writes.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Chat session persistence on the local filesystem."""

from __future__ import annotations

import json
import logging
import os
import shutil
import uuid
from datetime import datetime
from pathlib import Path

from core.vector_store import VectorStore

logger = logging.getLogger(__name__)

#: Maximum characters kept for auto-generated chat titles.
_TITLE_MAX_CHARS = 30


class ChatManager:
    """Create, list, load and delete chats stored under ``<data_dir>/chats``."""

    def __init__(self, data_dir: Path):
        self.chats_dir = data_dir / "chats"
        self.chats_dir.mkdir(parents=True, exist_ok=True)
        self.clean_empty_chats()

    # ------------------------------------------------------------------ #
    #  Housekeeping                                                       #
    # ------------------------------------------------------------------ #
    def clean_empty_chats(self) -> None:
        """Delete chat folders that contain no messages."""
        if not self.chats_dir.exists():
            return
        for folder in self.chats_dir.iterdir():
            if not folder.is_dir():
                continue
            msg_file = folder / "messages.json"
            try:
                if not msg_file.exists() or len(self._read_json(msg_file)) == 0:
                    shutil.rmtree(folder, ignore_errors=True)
            except Exception:
                logger.debug("Could not inspect chat folder %s", folder, exc_info=True)

    # ------------------------------------------------------------------ #
    #  Chat lifecycle                                                     #
    # ------------------------------------------------------------------ #
    def list_chats(self) -> list[dict]:
        """Return chat metadata sorted by most-recent activity."""
        chats: list[dict] = []
        for folder in self.chats_dir.iterdir():
            meta_file = folder / "meta.json"
            if folder.is_dir() and meta_file.exists():
                try:
                    chats.append(self._read_json(meta_file))
                except Exception:
                    logger.debug("Skipping unreadable chat metadata %s", meta_file)
        chats.sort(key=lambda meta: meta.get("updated_at", ""), reverse=True)
        return chats

    def create_chat(self, title: str = "New Chat") -> str:
        """Create a fresh chat folder and return its id."""
        chat_id = f"{datetime.now().strftime('%Y-%m-%d_%H-%M')}_{uuid.uuid4().hex[:4]}"
        chat_dir = self.chats_dir / chat_id
        chat_dir.mkdir(parents=True, exist_ok=True)
        (chat_dir / "attachments").mkdir(exist_ok=True)

        now_iso = datetime.now().isoformat()
        self._save_json(chat_dir / "meta.json", {
            "id": chat_id,
            "title": title,
            "created_at": now_iso,
            "updated_at": now_iso,
        })
        self._save_json(chat_dir / "messages.json", [])
        return chat_id

    def delete_chat(self, chat_id: str) -> None:
        """Remove a chat folder and its vectors from the store."""
        chat_dir = self.chats_dir / chat_id
        if not chat_dir.exists():
            return
        try:
            vstore = VectorStore(self.chats_dir.parent)
            vstore.delete_where({"chat_id": chat_id})
        except Exception as exc:
            logger.warning("Could not delete chat vectors for %s: %s", chat_id, exc)
        shutil.rmtree(chat_dir, ignore_errors=True)

    # ------------------------------------------------------------------ #
    #  Messages                                                           #
    # ------------------------------------------------------------------ #
    def load_messages(self, chat_id: str) -> list[dict]:
        """Return the message history of ``chat_id`` ([] when missing)."""
        msg_file = self.chats_dir / chat_id / "messages.json"
        if not msg_file.exists():
            return []
        try:
            data = self._read_json(msg_file)
            return data if isinstance(data, list) else []
        except Exception as exc:
            logger.warning("Could not read messages of chat %s: %s", chat_id, exc)
            return []

    def save_message(self, chat_id: str, role: str, content: str, sources: list | None = None) -> None:
        """Append one message and refresh the chat metadata."""
        chat_dir = self.chats_dir / chat_id
        messages = self.load_messages(chat_id)
        messages.append({
            "role": role,
            "content": content,
            "sources": sources or [],
            "timestamp": datetime.now().isoformat(),
        })
        self._save_json(chat_dir / "messages.json", messages)

        meta_file = chat_dir / "meta.json"
        if meta_file.exists():
            try:
                meta = self._read_json(meta_file)
            except Exception:
                logger.warning("Could not read metadata of chat %s", chat_id)
                return
            meta["updated_at"] = datetime.now().isoformat()
            if len(messages) == 1 and role == "user":
                # First user message becomes the chat title.
                meta["title"] = content[:_TITLE_MAX_CHARS] + ("..." if len(content) > _TITLE_MAX_CHARS else "")
            self._save_json(meta_file, meta)

    # ------------------------------------------------------------------ #
    #  Attachments                                                        #
    # ------------------------------------------------------------------ #
    def get_attachments(self, chat_id: str) -> list[dict]:
        """List the files attached to ``chat_id`` with name/path/size."""
        attachment_dir = self.chats_dir / chat_id / "attachments"
        if not attachment_dir.exists():
            return []
        files: list[dict] = []
        for item in attachment_dir.iterdir():
            if item.is_file():
                try:
                    files.append({
                        "name": item.name,
                        "path": str(item),
                        "size": item.stat().st_size,
                    })
                except OSError:
                    logger.debug("Attachment vanished while listing: %s", item)
        return files

    # ------------------------------------------------------------------ #
    #  JSON helpers (atomic writes)                                       #
    # ------------------------------------------------------------------ #
    def _read_json(self, path: Path):
        with path.open("r", encoding="utf-8") as fp:
            return json.load(fp)

    def _save_json(self, path: Path, data) -> None:
        """Write JSON atomically: temp file first, then atomic rename."""
        tmp_path = path.with_suffix(path.suffix + ".tmp")
        with tmp_path.open("w", encoding="utf-8") as fp:
            json.dump(data, fp, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
