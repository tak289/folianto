"""Thumbnails of the first page of documents, stored in the database."""

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from folianto.libraries import LibraryError, resolve_document_path
from folianto.models import Document, DocumentStatus, Thumbnail
from folianto.pdf import PdfError, render_thumbnail

log = logging.getLogger(__name__)

WIDTH = 240
# Thumbnails rendered at the same time by this process.
MAX_RENDERING = 2
MAX_FAILURES = 10_000

_rendering = asyncio.Semaphore(MAX_RENDERING)
# Documents (and their checksum) whose first page could not be rendered.
_failed: dict[int, str | None] = {}


async def store_thumbnail(db: AsyncSession, document: Document) -> Thumbnail | None:
    """Render and store the thumbnail of ``document``. None if the file cannot be rendered."""
    try:
        path = resolve_document_path(document.folder.path, document.relative_path)
        rendered = await asyncio.to_thread(render_thumbnail, path, WIDTH)
    except (LibraryError, OSError, PdfError) as error:
        if isinstance(error, PdfError):
            _remember_failure(document)
        log.warning("no thumbnail", extra={"document": document.id, "error": str(error)})
        return None
    thumbnail = await db.get(Thumbnail, document.id)
    if thumbnail is None:
        thumbnail = Thumbnail(document_id=document.id)
        db.add(thumbnail)
    thumbnail.sha256 = document.sha256
    thumbnail.image = rendered.image
    thumbnail.width = rendered.width
    thumbnail.height = rendered.height
    await db.flush()
    return thumbnail


async def thumbnail(db: AsyncSession, document: Document) -> Thumbnail | None:
    """The stored thumbnail of ``document``, rendered now if it is missing or outdated.

    Rendering is limited, because anyone who may read a document can ask for it: only documents
    that the worker could read, a few at a time, and not again after it failed.
    """
    stored = await db.get(Thumbnail, document.id)
    if stored is not None and stored.sha256 == document.sha256:
        return stored
    if document.status is not DocumentStatus.INDEXED or _has_failed(document):
        return stored
    await db.commit()  # do not keep a database connection while waiting and rendering
    async with _rendering:
        if _has_failed(document):  # by another request in the meantime
            return stored
        return await store_thumbnail(db, document) or stored


def _has_failed(document: Document) -> bool:
    return document.id in _failed and _failed[document.id] == document.sha256


def _remember_failure(document: Document) -> None:
    if len(_failed) >= MAX_FAILURES:
        _failed.clear()
    _failed[document.id] = document.sha256
