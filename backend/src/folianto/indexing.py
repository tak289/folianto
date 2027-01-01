"""Indexing: stores the extracted text of a document for full-text search."""

import asyncio
import logging
from datetime import UTC, datetime

from sqlalchemy import delete, text
from sqlalchemy.ext.asyncio import AsyncSession

from folianto.language import detect_language, search_config
from folianto.libraries import resolve_document_path
from folianto.models import Document, DocumentStatus, Page
from folianto.pdf import ExtractedDocument, extract, sha256
from folianto.thumbnails import store_thumbnail

log = logging.getLogger(__name__)

INSERT_PAGE = text(
    "INSERT INTO pages (document_id, number, text, tsv, simple_tsv) "
    "VALUES (:document_id, :number, :text, to_tsvector(CAST(:config AS regconfig), :text), "
    "to_tsvector('simple', :text))"
)


async def store_extraction(
    db: AsyncSession, document: Document, extracted: ExtractedDocument, checksum: str
) -> None:
    """Replace the pages of ``document`` with ``extracted`` and mark it indexed."""
    language = detect_language("\n".join(extracted.pages))
    config = search_config(language)
    await db.execute(delete(Page).where(Page.document_id == document.id))
    if extracted.pages:
        await db.execute(
            INSERT_PAGE,
            [
                {"document_id": document.id, "number": number, "text": page, "config": config}
                for number, page in enumerate(extracted.pages, start=1)
            ],
        )
    document.sha256 = checksum
    document.page_count = extracted.page_count
    document.metadata_title = extracted.title
    document.author = extracted.author
    document.language = language
    document.search_config = config
    document.needs_ocr = extracted.needs_ocr
    document.ocr_at = None
    document.status = DocumentStatus.INDEXED
    document.error = None
    document.indexed_at = datetime.now(UTC)
    await db.flush()


async def locked_document(db: AsyncSession, document_id: int) -> Document | None:
    """The current state of a document, locked until the end of the transaction, so that
    indexing and OCR do not store its text at the same time."""
    return await db.get(
        Document, document_id, with_for_update={"of": Document}, populate_existing=True
    )


async def index_document(db: AsyncSession, document: Document) -> None:
    """Read a document from its library folder and index it. Failures are recorded on it."""
    path = resolve_document_path(document.folder.path, document.relative_path)
    try:
        # In a thread, so that the worker can go on with other jobs.
        extracted = await asyncio.to_thread(extract, path)
        checksum = await asyncio.to_thread(sha256, path)
    except Exception as error:
        log.exception("extraction failed", extra={"document": document.id, "path": str(path)})
        document.status = DocumentStatus.FAILED
        document.error = str(error)[:2000]
        await db.flush()
        return
    await locked_document(db, document.id)
    await store_extraction(db, document, extracted, checksum)
    await store_thumbnail(db, document)
    log.info(
        "document indexed",
        extra={
            "document": document.id,
            "path": str(path),
            "pages": extracted.page_count,
            "language": document.language,
            "needs_ocr": document.needs_ocr,
        },
    )
