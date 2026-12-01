# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — recover_data.py
#  Emergency recovery tool: rebuilds the per-book chunk JSON files directly
#  from the ChromaDB SQLite storage, without needing a running ChromaDB.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Rebuild per-book chunk JSON files straight from the ChromaDB SQLite store."""

import json
import sqlite3
import traceback
from collections import defaultdict
from pathlib import Path

from config import data_path, load_config
from core.pdf_scanner import safe_file_stem

#: Extracts document text plus book/category/page metadata for every stored chunk.
_CHUNK_QUERY = """
    SELECT
        m_doc.string_value  AS document,
        m_book.string_value AS book_name,
        m_cat.string_value  AS category,
        m_page.int_value    AS page
    FROM embedding_metadata m_doc
    JOIN embeddings e ON m_doc.id = e.id
    LEFT JOIN embedding_metadata m_book ON e.id = m_book.id AND m_book.key = 'book_name'
    LEFT JOIN embedding_metadata m_cat  ON e.id = m_cat.id  AND m_cat.key  = 'category'
    LEFT JOIN embedding_metadata m_page ON e.id = m_page.id AND m_page.key = 'page'
    WHERE m_doc.key = '_document'
"""


def _group_rows_by_book(rows: list) -> dict:
    """Group raw ``(document, book_name, category, page)`` rows per book."""
    books_data: defaultdict = defaultdict(list)
    for document, book_name, category, page in rows:
        if not book_name:
            continue
        books_data[(book_name, category or "Uncategorized")].append({
            "page": page or 1,
            "text": document,
        })
    return books_data


def recover_from_sqlite() -> None:
    """Restore chunk JSON files for all books found in the SQLite storage."""
    cfg = load_config()
    db_file = data_path(cfg) / "chroma_db" / "chroma.sqlite3"
    chunks_dir = data_path(cfg) / "chunks"
    chunks_dir.mkdir(parents=True, exist_ok=True)

    if not db_file.exists():
        print(f"❌ Database file not found at: {db_file}")
        return

    print(f"Connecting directly to SQLite: {db_file} ...")
    try:
        # Read-only connection: recovery never risks locking or corrupting the DB.
        conn = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
    except sqlite3.Error as exc:
        print(f"❌ Could not open database: {exc}")
        return

    try:
        cursor = conn.cursor()
        cursor.execute("SELECT id, name FROM collections")
        collections = cursor.fetchall()
        print(f"Found {len(collections)} collections in DB.")
        for _col_id, col_name in collections:
            print(f" - Collection: {col_name}")

        if not any("library_books" in name for _id, name in collections):
            print("❌ No 'library_books' collection found.")
            return

        print("\nExtracting text and metadata from SQLite (this is fast)...")
        cursor.execute(_CHUNK_QUERY)
        rows = cursor.fetchall()

        if not rows:
            print("❌ No text found in the metadata. Is the collection empty?")
            return

        print(f"✅ Found {len(rows)} text chunks in database.")

        books_data = _group_rows_by_book(rows)
        print(f"Rebuilding JSON files for {len(books_data)} books...")

        for (book_name, category), chunks in books_data.items():
            chunks_path = chunks_dir / f"{safe_file_stem(category, book_name)}.json"
            with chunks_path.open("w", encoding="utf-8") as fp:
                json.dump(chunks, fp, ensure_ascii=False, indent=2)
            print(f"  -> Restored: {book_name} ({len(chunks)} chunks)")

        print("\n🎉 Recovery complete! All JSON files have been restored from the SQLite database.")
        print("You can now run 'python main.py' and see your books marked as 'Indexed'.")

    except Exception:
        print("\n❌ FATAL ERROR during recovery:")
        traceback.print_exc()
    finally:
        conn.close()


if __name__ == "__main__":
    recover_from_sqlite()
