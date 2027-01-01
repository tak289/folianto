"""Optical character recognition for scanned documents without a text layer.

Uses Tesseract through PyMuPDF. The recognised text is stored like extracted text, so scans
become searchable; the files themselves are never changed.
"""

import asyncio
import logging
import shutil
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto.config import Settings
from folianto.db import session_scope
from folianto.indexing import locked_document, store_extraction
from folianto.libraries import resolve_document_path
from folianto.models import Document, DocumentStatus
from folianto.pdf import ExtractedDocument, recognise_pages

log = logging.getLogger(__name__)

Recogniser = Callable[[Path, str, int], list[str]]


def available(settings: Settings) -> bool:
    """True if OCR is switched on and Tesseract is installed."""
    return settings.ocr_enabled and shutil.which("tesseract") is not None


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
    document_id: int, settings: Settings, recognise: Recogniser | None = None
) -> bool:
    """Recognise the text of a scanned document and index it. True if text was stored.

    Recognition takes minutes to hours, so no transaction is open meanwhile. If the file has
    changed by then, the result is dropped: the new version goes through OCR on its own.
    """
    async with session_scope() as db:
        document = await db.get(Document, document_id)
        if document is None or not document.needs_ocr:
            log.info("nothing to recognise", extra={"document": document_id})
            return False
        path = resolve_document_path(document.folder.path, document.relative_path)
        checksum = document.sha256
    recognise = recognise or recognise_pages
    started = datetime.now(UTC)
    pages: list[str] | None = None
    try:
        pages = await asyncio.to_thread(recognise, path, settings.ocr_languages, settings.ocr_dpi)
    except Exception:
        log.exception("OCR failed", extra={"document": document_id, "path": str(path)})
    async with session_scope() as db:
        document = await locked_document(db, document_id)
        if document is None or document.sha256 != checksum:
            log.info("file changed during OCR, result dropped", extra={"document": document_id})
            return False
        if pages is not None:
            extracted = ExtractedDocument(
                pages=pages, title=document.metadata_title, author=document.author
            )
            await store_extraction(db, document, extracted, checksum or "")
        document.ocr_at = started
        language = document.language
    if pages is None:
        return False
    log.info(
        "document recognised",
        extra={
            "document": document_id,
            "path": str(path),
            "pages": len(pages),
            "language": language,
            "seconds": round((datetime.now(UTC) - started).total_seconds(), 1),
        },
    )
    return True
