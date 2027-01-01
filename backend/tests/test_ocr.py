import asyncio
import logging
import shutil
from pathlib import Path

import pytest
from procrastinate import testing
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import jobs, libraries, ocr, pdf
from folianto.api.v1.documents import documents_out
from folianto.config import Settings
from folianto.indexing import index_document
from folianto.models import Document, Page
from folianto.scanner import scan_folder
from tests.helpers import GERMAN, make_pdf, make_scan

needs_tesseract = pytest.mark.skipif(
    shutil.which("tesseract") is None, reason="Tesseract is not installed"
)


async def indexed(db: AsyncSession, folder: Path) -> Document:
    library = await libraries.save_library(
        db, None, name="Scans", description="", folders=[str(folder)], group_ids=[]
    )
    await scan_folder(db, library.folders[0])
    document = await db.scalar(select(Document))
    assert document is not None
    await index_document(db, document)
    await db.commit()
    return document  # type: ignore[no-any-return]


def fake_ocr(texts: list[str]):  # type: ignore[no-untyped-def]
    def recognise(path: Path, languages: str, dpi: int) -> list[str]:
        return texts

    return recognise


async def recognised(db: AsyncSession, document: Document, texts: list[str]) -> bool:
    """Run OCR with these results and load the document again."""
    done = await ocr.ocr_document(document.id, Settings(), recognise=fake_ocr(texts))
    await db.refresh(document)
    return done


async def test_ocr_text_becomes_searchable(db: AsyncSession, tmp_path: Path) -> None:
    make_pdf(tmp_path / "scan.pdf", ["", ""])
    document = await indexed(db, tmp_path)
    assert document.needs_ocr and document.text_source == "pdf"
    assert await recognised(db, document, ["", GERMAN])
    assert (document.needs_ocr, document.text_source, document.language) == (False, "ocr", "de")
    assert document.ocr_at is not None
    assert (await documents_out(db, [document.id]))[document.id].text_source == "ocr"
    texts = (await db.scalars(select(Page.text).order_by(Page.number))).all()
    assert texts == ["", GERMAN]


async def test_ocr_without_result_is_not_repeated(db: AsyncSession, tmp_path: Path) -> None:
    make_pdf(tmp_path / "scan.pdf", [""])
    document = await indexed(db, tmp_path)
    assert await recognised(db, document, [""])
    assert document.needs_ocr and document.ocr_at is not None and document.text_source == "pdf"
    assert not ocr.pending(document)


async def test_documents_with_text_are_skipped(db: AsyncSession, tmp_path: Path) -> None:
    make_pdf(tmp_path / "text.pdf", [GERMAN])
    document = await indexed(db, tmp_path)
    assert not await recognised(db, document, ["x"])
    assert document.text_source == "pdf"


async def test_ocr_failure_is_logged(
    db: AsyncSession, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    make_pdf(tmp_path / "scan.pdf", [""])
    document = await indexed(db, tmp_path)

    def broken(path: Path, languages: str, dpi: int) -> list[str]:
        raise RuntimeError("tesseract failed")

    caplog.set_level(logging.ERROR, logger="folianto.ocr")
    assert not await ocr.ocr_document(document.id, Settings(), recognise=broken)
    await db.refresh(document)
    assert "OCR failed" in caplog.text
    assert document.needs_ocr and document.ocr_at is not None


async def test_file_replaced_during_ocr_keeps_the_new_text(
    db: AsyncSession, tmp_path: Path
) -> None:
    path = make_pdf(tmp_path / "scan.pdf", [""])
    document = await indexed(db, tmp_path)
    loop = asyncio.get_running_loop()

    async def replace() -> None:
        make_pdf(path, [GERMAN, GERMAN])
        await index_document(db, document)
        await db.commit()

    def slow(path: Path, languages: str, dpi: int) -> list[str]:
        # No transaction of the OCR job is open meanwhile, so indexing does not have to wait.
        asyncio.run_coroutine_threadsafe(replace(), loop).result(timeout=10)
        return ["old text"]

    assert not await ocr.ocr_document(document.id, Settings(), recognise=slow)
    await db.refresh(document)
    assert (document.page_count, document.needs_ocr, document.ocr_at) == (2, False, None)
    assert "old text" not in (await db.scalars(select(Page.text))).all()


async def test_reindexing_resets_ocr(db: AsyncSession, tmp_path: Path) -> None:
    make_pdf(tmp_path / "scan.pdf", [""])
    document = await indexed(db, tmp_path)
    assert await recognised(db, document, [GERMAN])
    await index_document(db, document)
    assert (document.text_source, document.ocr_at, document.needs_ocr) == ("pdf", None, True)


async def test_available(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda name: None)
    assert not ocr.available(Settings())
    monkeypatch.setattr(shutil, "which", lambda name: "/usr/bin/tesseract")
    assert ocr.available(Settings())
    assert not ocr.available(Settings(ocr_enabled=False))


async def test_indexing_queues_ocr_for_scans(
    db: AsyncSession,
    queue: testing.InMemoryConnector,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ocr, "available", lambda settings: True)
    make_pdf(tmp_path / "scan.pdf", [""])
    make_pdf(tmp_path / "text.pdf", [GERMAN])
    library = await libraries.save_library(
        db, None, name="Scans", description="", folders=[str(tmp_path)], group_ids=[]
    )
    await db.commit()
    async with jobs.app.open_async():
        await jobs.scan_library(library.id)
        for job in list(queue.jobs.values()):
            await jobs.index(**job["args"])
        scan = await db.scalar(select(Document).where(Document.relative_path == "scan.pdf"))
        assert scan is not None
        scan_id = scan.id
        ocr_jobs = [j for j in queue.jobs.values() if j["task_name"] == "folianto.ocr_document"]
        assert [j["args"] for j in ocr_jobs] == [{"document_id": scan_id}]

        monkeypatch.setattr(ocr, "recognise_pages", fake_ocr([GERMAN]))
        await jobs.ocr_task(scan_id)
        await jobs.ocr_task(999)  # removed in the meantime
        text_document = await db.scalar(
            select(Document.id).where(Document.relative_path == "text.pdf")
        )
        assert text_document is not None
        await jobs.ocr_task(text_document)  # has a text layer: nothing to do
    db.expire_all()
    recognised = await db.get(Document, scan_id)
    assert recognised is not None and recognised.text_source == "ocr"


async def test_periodic_scan_queues_pending_ocr(
    db: AsyncSession,
    queue: testing.InMemoryConnector,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    make_pdf(tmp_path / "scan.pdf", [""])
    document = await indexed(db, tmp_path)
    monkeypatch.setattr(ocr, "available", lambda settings: False)
    async with jobs.app.open_async():
        await jobs.scan_all(0)
        assert not [j for j in queue.jobs.values() if j["task_name"] == "folianto.ocr_document"]
        monkeypatch.setattr(ocr, "available", lambda settings: True)
        await jobs.scan_all(0)
        ocr_jobs = [j for j in queue.jobs.values() if j["task_name"] == "folianto.ocr_document"]
    assert [j["args"] for j in ocr_jobs] == [{"document_id": document.id}]


@needs_tesseract
def test_recognise_pages_reads_a_scan(tmp_path: Path) -> None:
    path = make_scan(tmp_path / "scan.pdf", [GERMAN])
    [text] = pdf.recognise_pages(path, "deu+eng", 300)
    assert "Waschmaschine" in text


@needs_tesseract
async def test_scanned_manual_is_found_after_ocr(db: AsyncSession, tmp_path: Path) -> None:
    make_scan(tmp_path / "scan.pdf", [GERMAN])
    document = await indexed(db, tmp_path)
    assert document.needs_ocr
    assert await ocr.ocr_document(document.id, Settings())
    count = await db.scalar(
        select(func.count()).select_from(Page).where(Page.text.contains("Waschmaschine"))
    )
    assert count == 1
