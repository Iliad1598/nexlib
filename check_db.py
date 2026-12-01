# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — check_db.py
#  Command-line inspector for the local ChromaDB vector store: prints every
#  collection, its vector count and a sample of the stored metadata.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Inspect the local ChromaDB vector store from the command line."""

import chromadb

from config import data_path, load_config


def check() -> None:
    """Print a summary of every collection inside the vector database."""
    cfg = load_config()
    db_path = data_path(cfg) / "chroma_db"
    print(f"Checking DB at: {db_path}")

    if not db_path.exists():
        print("❌ DB folder does not exist!")
        return

    client = chromadb.PersistentClient(path=str(db_path))

    try:
        collections = client.list_collections()
    except Exception as exc:  # pragma: no cover - environment specific
        print(f"Error listing collections: {exc}")
        return

    print(f"\nFound {len(collections)} collections:\n")
    print("-" * 50)

    for col in collections:
        # chromadb >= 0.4 returns collection objects; older versions return names.
        col_name = col.name if hasattr(col, "name") else col
        print(f"📁 Collection Name: {col_name}")

        try:
            collection = client.get_collection(name=col_name)
            count = collection.count()
            print(f"   🔢 Total Vectors (Chunks): {count}")

            if count > 0:
                peek = collection.peek(limit=1)
                metadatas = peek.get("metadatas") or []
                print(f"   📝 Sample Metadata: {metadatas[0] if metadatas else 'None'}")
        except Exception as exc:  # pragma: no cover - environment specific
            print(f"   ❌ Could not read this collection: {exc}")
        print("-" * 50)


if __name__ == "__main__":
    check()
