"""Optical character recognition for scanned documents without a text layer.

Uses Tesseract through PyMuPDF. The recognised text is stored like extracted text, so scans
become searchable; the files themselves are never changed.
"""

import asyncio
import logging
import shutil
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pymupdf
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto.config import Settings
from folianto.indexing import store_extraction
from folianto.libraries import resolve_document_path
from folianto.models import Document, DocumentStatus
from folianto.pdf import ExtractedDocument, clean_text

log = logging.getLogger(__name__)

Recogniser = Callable[[Path, str, int], list[str]]

# MuPDF's Tesseract binding (Leptonica) must not be used from two threads at once, so the
# worker recognises one document at a time.
_TESSERACT = threading.Lock()


def available(settings: Settings) -> bool:
    """True if OCR is switched on and Tesseract is installed."""
    return settings.ocr_enabled and shutil.which("tesseract") is not None


def recognise_pages(path: Path, languages: str, dpi: int) -> list[str]:
    """Recognise the text of every page of the PDF at ``path`` with Tesseract."""
    with _TESSERACT, pymupdf.open(path) as document:
        return [
            clean_text(page.get_textpage_ocr(language=languages, dpi=dpi, full=True).extractText())
            for page in document
        ]


def pending(document: Document) -> bool:
    """True if ``document`` needs OCR and has not been through it since it was indexed."""
    return (
        document.status == DocumentStatus.INDEXED and document.needs_ocr and document.ocr_at is None
    )


async def pending_ids(db: AsyncSession) -> list[int]:
    """Documents waiting for OCR."""
    query = select(Document.id).where(
        Document.status == DocumentStatus.INDEXED,
        Document.needs_ocr.is_(True),
        Document.ocr_at.is_(None),
    )
    return list((await db.scalars(query.order_by(Document.id))).all())


async def ocr_document(
    db: AsyncSession, document: Document, settings: Settings, recognise: Recogniser | None = None
) -> bool:
    """Recognise the text of a scanned document and index it. True if text was stored."""
    if not document.needs_ocr:
        return False
    recognise = recognise or recognise_pages
    path = resolve_document_path(document.folder.path, document.relative_path)
    started = datetime.now(UTC)
    try:
        pages = await asyncio.to_thread(recognise, path, settings.ocr_languages, settings.ocr_dpi)
    except Exception:
        log.exception("OCR failed", extra={"document": document.id, "path": str(path)})
        document.ocr_at = started
        await db.flush()
        return False
    extracted = ExtractedDocument(
        pages=pages, title=document.metadata_title, author=document.author
    )
    await store_extraction(db, document, extracted, document.sha256 or "")
    document.ocr_at = started
    await db.flush()
    log.info(
        "document recognised",
        extra={
            "document": document.id,
            "path": str(path),
            "pages": len(pages),
            "language": document.language,
            "seconds": round((datetime.now(UTC) - started).total_seconds(), 1),
        },
    )
    return True
