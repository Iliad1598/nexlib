# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — core/chunker.py
#  Splits page-level text into retrieval-friendly chunks using a recursive
#  character splitter tuned for mixed Persian/English books.
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""Page text chunking for the RAG pipeline."""

from __future__ import annotations

from langchain_text_splitters import RecursiveCharacterTextSplitter

#: Separator priority: paragraphs first, then lines, sentences and words.
_SEPARATORS = ["\n\n", "\n", ".", " ", ""]


def chunk_pages(
    pages_data: list[dict],
    chunk_size: int = 500,
    chunk_overlap: int = 50,
) -> list[dict]:
    """Split page-level text into overlapping chunks.

    Parameters
    ----------
    pages_data:
        ``[{"page": 1, "text": "..."}, ...]`` as produced by the extractor.
    chunk_size:
        Maximum number of characters per chunk.
    chunk_overlap:
        Number of characters shared between consecutive chunks.

    Returns
    -------
    list[dict]
        ``[{"text": "...", "page": 1, "chunk_index": 0}, ...]`` where
        ``chunk_index`` is a global, zero-based position inside the book.
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=_SEPARATORS,
    )

    all_chunks: list[dict] = []

    for page_info in pages_data:
        page_num = page_info["page"]
        for text in splitter.split_text(page_info["text"]):
            if not text.strip():  # Skip whitespace-only fragments.
                continue
            all_chunks.append({
                "text": text,
                "page": page_num,
                "chunk_index": len(all_chunks),
            })

    return all_chunks
