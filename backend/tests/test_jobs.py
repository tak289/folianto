from pathlib import Path

import pytest
from procrastinate import schema, testing
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import jobs, libraries
from folianto.models import Document, DocumentStatus, Library
from tests.helpers import GERMAN, make_pdf


@pytest.mark.parametrize(
    ("minutes", "cron"),
    [(5, "*/5 * * * *"), (0, "*/1 * * * *"), (60, "0 * * * *"), (240, "0 * * * *")],
)
def test_scan_cron(minutes: int, cron: str) -> None:
    assert jobs.scan_cron(minutes) == cron


async def test_defer_scan_only_once(queue: testing.InMemoryConnector) -> None:
    async with jobs.app.open_async():
        assert await jobs.defer_scan(7) is True
        assert await jobs.defer_scan(7) is False
    [job] = queue.jobs.values()
    assert (job["task_name"], job["args"]) == ("folianto.scan_library", {"library_id": 7})


async def test_defer_indexing_only_once(queue: testing.InMemoryConnector) -> None:
    async with jobs.app.open_async():
        await jobs.defer_indexing(3)
        await jobs.defer_indexing(3)
    assert [job["args"] for job in queue.jobs.values()] == [{"document_id": 3}]


async def test_ensure_schema_skips_existing(queue: testing.InMemoryConnector) -> None:
    queue.execute_query_one_async = _returning({"exists": True})  # type: ignore[method-assign]
    assert await jobs.ensure_schema() is False


async def test_ensure_schema_creates_missing(
    queue: testing.InMemoryConnector, monkeypatch: pytest.MonkeyPatch
) -> None:
    queue.execute_query_one_async = _returning({"exists": False})  # type: ignore[method-assign]
    applied: list[bool] = []

    async def apply(self: schema.SchemaManager) -> None:
        applied.append(True)

    monkeypatch.setattr(schema.SchemaManager, "apply_schema_async", apply)
    assert await jobs.ensure_schema() is True
    assert applied == [True]


async def test_run_worker(
    queue: testing.InMemoryConnector, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, object]] = []

    async def fake_run(**kwargs: object) -> None:
        calls.append(kwargs)

    monkeypatch.setattr(jobs.app, "run_worker_async", fake_run)
    await jobs.run_worker(concurrency=3)
    assert calls == [{"concurrency": 3, "install_signal_handlers": True}]


def _returning(value: dict[str, bool]):  # type: ignore[no-untyped-def]
    async def query(*args: object, **kwargs: object) -> dict[str, bool]:
        return value

    return query


async def _library(db: AsyncSession, folder: Path) -> Library:
    library = await libraries.save_library(
        db, None, name="Manuals", description="", folders=[str(folder)], group_ids=[]
    )
    await db.commit()
    return library


async def test_scan_and_index_pipeline(
    db: AsyncSession, queue: testing.InMemoryConnector, tmp_path: Path
) -> None:
    make_pdf(tmp_path / "washer.pdf", [GERMAN])
    library = await _library(db, tmp_path)
    async with jobs.app.open_async():
        assert await jobs.scan_library(library.id) == 1
        [job] = queue.jobs.values()
        await jobs.index(**job["args"])
    db.expire_all()
    document = await db.scalar(select(Document))
    assert document is not None
    assert document.status == DocumentStatus.INDEXED
    assert document.language == "de"


async def test_scan_unknown_library(db: AsyncSession, queue: testing.InMemoryConnector) -> None:
    assert await jobs.scan_library(999) == 0


async def test_index_unknown_document(db: AsyncSession) -> None:
    await jobs.index(999)


async def test_scan_all_queues_every_library(
    db: AsyncSession, queue: testing.InMemoryConnector, tmp_path: Path
) -> None:
    library = await _library(db, tmp_path)
    async with jobs.app.open_async():
        await jobs.scan_all(0)
    assert [job["args"] for job in queue.jobs.values()] == [{"library_id": library.id}]


async def test_defer_ocr_only_once(queue: testing.InMemoryConnector) -> None:
    async with jobs.app.open_async():
        await jobs.defer_ocr(4)
        await jobs.defer_ocr(4)
    assert [job["args"] for job in queue.jobs.values()] == [{"document_id": 4}]
