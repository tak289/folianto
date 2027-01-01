import asyncio
import time
from pathlib import Path

import httpx2 as httpx
import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import thumbnails
from folianto.db import get_sessionmaker
from folianto.models import Document, DocumentStatus, Thumbnail, User
from folianto.pdf import PdfTimeoutError, RenderedImage
from tests.helpers import USER_PASSWORD, indexed_library, login


async def washer(db: AsyncSession) -> Document:
    document = await db.scalar(select(Document).where(Document.relative_path == "washer.pdf"))
    assert document is not None
    return document


async def test_indexing_stores_a_thumbnail(db: AsyncSession, tmp_path: Path) -> None:
    await indexed_library(db, tmp_path / "manuals", [])
    document = await washer(db)
    thumbnail = await db.get(Thumbnail, document.id)
    assert thumbnail is not None
    assert thumbnail.image[:2] == b"\xff\xd8"
    assert thumbnail.width == thumbnails.WIDTH
    assert thumbnail.sha256 == document.sha256


async def test_thumbnail_is_created_on_demand_and_renewed(db: AsyncSession, tmp_path: Path) -> None:
    await indexed_library(db, tmp_path / "manuals", [])
    document = await washer(db)
    await db.delete(await db.get(Thumbnail, document.id))
    await db.flush()
    created = await thumbnails.thumbnail(db, document)
    assert created is not None and created.sha256 == document.sha256
    assert await thumbnails.thumbnail(db, document) is created
    document.sha256 = "changed"
    renewed = await thumbnails.thumbnail(db, document)
    assert renewed is not None and renewed.sha256 == "changed"


async def test_no_thumbnail_without_file(db: AsyncSession, tmp_path: Path) -> None:
    await indexed_library(db, tmp_path / "manuals", [])
    document = await washer(db)
    await db.delete(await db.get(Thumbnail, document.id))
    await db.flush()
    (tmp_path / "manuals" / "washer.pdf").unlink()
    assert await thumbnails.thumbnail(db, document) is None


async def test_thumbnail_api(
    admin_client: httpx.AsyncClient, db: AsyncSession, reader: User, tmp_path: Path
) -> None:
    await indexed_library(db, tmp_path / "manuals", [])
    document = await washer(db)
    response = await admin_client.get(f"/api/v1/documents/{document.id}/thumbnail")
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.headers["cache-control"] == "private, max-age=86400"
    etag = response.headers["etag"]
    cached = await admin_client.get(
        f"/api/v1/documents/{document.id}/thumbnail", headers={"If-None-Match": etag}
    )
    assert cached.status_code == 304
    assert (await admin_client.get("/api/v1/documents/999/thumbnail")).status_code == 404

    (tmp_path / "manuals" / "washer.pdf").unlink()
    await db.delete(await db.get(Thumbnail, document.id))
    await db.commit()
    assert (await admin_client.get(f"/api/v1/documents/{document.id}/thumbnail")).status_code == 404

    # Readers see thumbnails only of libraries they may read.
    admin_client.cookies.clear()
    await login(admin_client, "reader", USER_PASSWORD)
    coffee = await db.scalar(select(Document).where(Document.relative_path == "sub/coffee.pdf"))
    assert coffee is not None
    assert (await admin_client.get(f"/api/v1/documents/{coffee.id}/thumbnail")).status_code == 404


async def without_thumbnail(db: AsyncSession, folder: Path) -> Document:
    await indexed_library(db, folder, [])
    document = await washer(db)
    await db.delete(await db.get(Thumbnail, document.id))
    await db.commit()
    return document


async def test_a_failed_thumbnail_is_not_tried_again(
    db: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    document = await without_thumbnail(db, tmp_path / "manuals")
    calls = 0

    def fail(path: Path, width: int) -> RenderedImage:
        nonlocal calls
        calls += 1
        time.sleep(0.05)
        raise PdfTimeoutError("too slow")

    monkeypatch.setattr(thumbnails, "_failed", {})
    monkeypatch.setattr(thumbnails, "_rendering", asyncio.Semaphore(1))
    monkeypatch.setattr(thumbnails, "MAX_FAILURES", 1)
    monkeypatch.setattr(thumbnails, "render_thumbnail", fail)
    async with get_sessionmaker()() as other:
        results = await asyncio.gather(
            thumbnails.thumbnail(db, document), thumbnails.thumbnail(other, document)
        )
    assert list(results) == [None, None]
    assert calls == 1
    document.sha256 = "changed"  # a new version of the file gets a new chance
    assert await thumbnails.thumbnail(db, document) is None
    assert calls == 2
    assert thumbnails._failed == {document.id: "changed"}


async def test_documents_the_worker_has_not_read_are_not_rendered(
    db: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    document = await without_thumbnail(db, tmp_path / "manuals")
    monkeypatch.setattr(thumbnails, "render_thumbnail", None)
    for status in (DocumentStatus.PENDING, DocumentStatus.FAILED):
        document.status = status
        assert await thumbnails.thumbnail(db, document) is None
