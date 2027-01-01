import asyncio
import os
import signal
from pathlib import Path

import pytest
from procrastinate import schema, testing
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import backups, jobs, libraries
from folianto.config import get_settings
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


async def test_confirmed_scan_is_queued_next_to_a_normal_one(
    queue: testing.InMemoryConnector,
) -> None:
    async with jobs.app.open_async():
        assert await jobs.defer_scan(7) is True
        assert await jobs.defer_scan(7, allow_empty=True) is True
        assert await jobs.defer_scan(7, allow_empty=True) is False
        assert await jobs.defer_scan(7, allow_empty=True, retry_failed=True) is True
    assert [job["args"] for job in queue.jobs.values()] == [
        {"library_id": 7},
        {"library_id": 7, "allow_empty": True},
        {"library_id": 7, "allow_empty": True, "retry_failed": True},
    ]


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
        if len(calls) == 2:
            os.kill(os.getpid(), signal.SIGTERM)
        await asyncio.sleep(60)

    monkeypatch.setattr(jobs.app, "run_worker_async", fake_run)
    await asyncio.wait_for(jobs.run_worker(concurrency=3), timeout=10)
    assert calls == [
        {"queues": [*jobs.QUEUES], "concurrency": 3, "install_signal_handlers": False},
        {"queues": ["ocr"], "concurrency": 1, "install_signal_handlers": False},
    ]


async def test_worker_stops_when_one_part_fails(
    queue: testing.InMemoryConnector, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_run(**kwargs: object) -> None:
        if kwargs["concurrency"] == 1:
            raise RuntimeError("database gone")
        await asyncio.sleep(60)

    monkeypatch.setattr(jobs.app, "run_worker_async", fake_run)
    with pytest.raises(ExceptionGroup, match="unhandled errors"):
        await asyncio.wait_for(jobs.run_worker(), timeout=10)


async def test_finished_jobs_are_removed(
    queue: testing.InMemoryConnector, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[dict[str, object]] = []

    async def delete_old_jobs(self: object, **kwargs: object) -> None:
        calls.append(kwargs)

    monkeypatch.setattr("procrastinate.manager.JobManager.delete_old_jobs", delete_old_jobs)
    async with jobs.app.open_async():
        await jobs.remove_old_jobs(0)
    everything = {"include_failed": True, "include_cancelled": True, "include_aborted": True}
    assert calls == [{"nb_hours": 24}, {"nb_hours": 720, **everything}]
    registered = jobs.app.periodic_registry.periodic_tasks
    assert ("folianto.remove_old_jobs", "remove_old_jobs") in registered


def test_every_queue_has_a_worker() -> None:
    queues = {task.queue for name, task in jobs.app.tasks.items() if name.startswith("folianto.")}
    assert queues == {*jobs.QUEUES, jobs.OCR_QUEUE}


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


def test_backup_schedule_is_checked_every_five_minutes() -> None:
    registered = jobs.app.periodic_registry.periodic_tasks
    assert registered[("folianto.scheduled_backup", "backup_check")].cron == "*/5 * * * *"


async def test_defer_backup_only_once(queue: testing.InMemoryConnector) -> None:
    async with jobs.app.open_async():
        assert await jobs.defer_backup() is True
        assert await jobs.defer_backup() is False
    [job] = queue.jobs.values()
    assert job["task_name"] == "folianto.backup"


DUMP = '#!/bin/sh\nfor a; do case $a in --file=*) echo PGDMP > "${a#--file=}";; esac; done\n'


def fake_pg_dump(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    program = tmp_path / "pg_dump"
    program.write_text(DUMP)
    program.chmod(0o755)
    monkeypatch.setenv("FOLIANTO_PG_DUMP", str(program))
    monkeypatch.setenv("FOLIANTO_BACKUP_DIR", str(tmp_path / "backups"))
    get_settings.cache_clear()
    return tmp_path / "backups"


async def test_backup_task_makes_a_manual_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = fake_pg_dump(tmp_path, monkeypatch)
    name = await jobs.backup_task()
    assert [(b.name, b.kind) for b in backups.list_backups(directory)] == [(name, "manual")]


async def test_scheduled_backup_only_when_switched_on_and_due(
    db: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    directory = fake_pg_dump(tmp_path, monkeypatch)
    assert await jobs.scheduled_backup(0) is None  # off by default
    await backups.save_schedule(db, backups.Schedule(enabled=True, keep=1))
    await db.commit()
    directory.mkdir()
    (directory / "folianto-20200101T000000Z-scheduled.dump").write_text("old")
    (directory / "folianto-20200101T000000Z-manual.dump").write_text("kept")
    name = await jobs.scheduled_backup(0)
    assert [b.name for b in backups.list_backups(directory)] == [
        name,
        "folianto-20200101T000000Z-manual.dump",
    ]
    assert await jobs.scheduled_backup(0) is None  # already made for this day
