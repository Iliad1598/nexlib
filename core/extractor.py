# -*- coding: utf-8 -*-
# =============================================================================
#  nexlib — core/extractor.py
#  PDF text extraction: fast embedded-text mode plus a page-level OCR
#  fallback for scanned documents (requires Tesseract via PyMuPDF).
#
#  Author : Majid Mousavian Nezhadsadeghi
#  Project: nexlib (local RAG library assistant)
# =============================================================================
"""PDF text extraction with optional OCR fallback."""

from __future__ import annotations

import logging
from pathlib import Path

import pymupdf as fitz

fitz.TOOLS.mupdf_display_errors(False)

logger = logging.getLogger(__name__)

#: OCR raster resolution; 150 dpi is a good speed/quality compromise.
OCR_DPI = 150


def extract_pdf_text(
    pdf_path: Path,
    has_text: bool = True,
    ocr_language: str = "eng",
) -> list[dict]:
    """Extract per-page text from a PDF.

    Parameters
    ----------
    pdf_path:
        Path of the PDF file to process.
    has_text:
        ``True`` when the file already has a usable text layer. When
        ``False`` every page without embedded text is OCR-processed.
    ocr_language:
        Tesseract language code used by the OCR fallback.

    Returns
    -------
    list[dict]
        ``[{"page": 1, "text": "..."}, ...]`` for every non-empty page.
    """
    pages_data: list[dict] = []
    doc: fitz.Document | None = None

    try:
        doc = fitz.open(str(pdf_path))
        total_pages = len(doc)

        mode_str = "NORMAL TEXT" if has_text else "OCR (SLOW)"
        print(f"   -> [{mode_str}] Processing {total_pages} pages...", flush=True)

        for page_num in range(total_pages):
            try:
                page = doc.load_page(page_num)
                text = page.get_text("text", sort=True)

                # Scanned page inside an OCR-expected document.
                if not text.strip() and not has_text:
                    print(f"\r      [OCR] Page {page_num + 1} / {total_pages} ...", end="", flush=True)
                    try:
                        textpage = page.get_textpage_ocr(language=ocr_language, dpi=OCR_DPI)
                        text = page.get_text(textpage=textpage, sort=True)
                    except Exception:
                        logger.debug("OCR failed on page %d of %s", page_num + 1, pdf_path.name)
                        continue
                # Regular progress feedback for text-mode documents.
                elif page_num % 10 == 0:
                    print(f"\r      [TEXT] Page {page_num + 1} / {total_pages} ...", end="", flush=True)

                if text.strip():
                    pages_data.append({"page": page_num + 1, "text": text})

            except Exception:
                logger.debug("Failed to read page %d of %s", page_num + 1, pdf_path.name, exc_info=True)
                continue

        print()  # Newline after the \r progress line.

    except Exception as exc:
        logger.error("Failed to open PDF '%s': %s", pdf_path.name, exc)
        print(f"\n[ERROR] Failed to open PDF: {pdf_path.name}", flush=True)
    finally:
        # Always close the document, even when a page handler raises.
        if doc is not None:
            doc.close()

    return pages_data
