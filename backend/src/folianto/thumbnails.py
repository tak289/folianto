"""Thumbnails of the first page of documents, stored in the database."""

import asyncio
import logging

from sqlalchemy.ext.asyncio import AsyncSession

from folianto.libraries import LibraryError, resolve_document_path
from folianto.models import Document, Thumbnail
from folianto.pdf import render_thumbnail

log = logging.getLogger(__name__)

WIDTH = 240


async def store_thumbnail(db: AsyncSession, document: Document) -> Thumbnail | None:
    """Render and store the thumbnail of ``document``. None if the file cannot be rendered."""
    try:
        path = resolve_document_path(document.folder.path, document.relative_path)
        rendered = await asyncio.to_thread(render_thumbnail, path, WIDTH)
    except (LibraryError, OSError, ValueError, RuntimeError, IndexError) as error:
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
    """The stored thumbnail of ``document``, rendered now if it is missing or outdated."""
    stored = await db.get(Thumbnail, document.id)
    if stored is not None and stored.sha256 == document.sha256:
        return stored
    return await store_thumbnail(db, document) or stored
