from pathlib import Path

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import libraries
from folianto.indexing import index_document
from folianto.models import Document, DocumentStatus, Page
from folianto.pdf import ExtractedDocument
from folianto.scanner import scan_folder
from tests.helpers import ENGLISH, GERMAN, make_pdf


async def scanned(db: AsyncSession, folder: Path) -> list[Document]:
    library = await libraries.save_library(
        db, None, name="L", description="", folders=[str(folder)], group_ids=[]
    )
    await scan_folder(db, library.folders[0])
    return list((await db.scalars(select(Document).order_by(Document.relative_path))).all())


async def test_index_document_stores_pages_and_metadata(db: AsyncSession, tmp_path: Path) -> None:
    make_pdf(tmp_path / "manual.pdf", [GERMAN, GERMAN], title="Waschmaschine", author="ACME")
    [document] = await scanned(db, tmp_path)
    await index_document(db, document)
    assert document.status == DocumentStatus.INDEXED
    assert (document.page_count, document.metadata_title, document.author) == (
        2,
        "Waschmaschine",
        "ACME",
    )
    assert document.title == "Waschmaschine"
    assert (document.language, document.search_config) == ("de", "german")
    assert document.sha256 is not None
    assert not document.needs_ocr
    assert await db.scalar(select(func.count()).select_from(Page)) == 2

    # Re-indexing replaces the pages.
    make_pdf(tmp_path / "manual.pdf", [ENGLISH])
    await index_document(db, document)
    assert document.language == "en"
    assert await db.scalar(select(func.count()).select_from(Page)) == 1


async def test_junk_metadata_title_gives_way_to_file_name(db: AsyncSession, tmp_path: Path) -> None:
    make_pdf(tmp_path / "ACME_DX-12_Drill.pdf", [GERMAN], title="4711000815_202207")
    [document] = await scanned(db, tmp_path)
    await index_document(db, document)
    assert document.metadata_title == "4711000815_202207"
    assert document.title == "ACME DX-12 Drill"


async def test_scan_without_text_needs_ocr(db: AsyncSession, tmp_path: Path) -> None:
    make_pdf(tmp_path / "scan.pdf", ["", ""])
    [document] = await scanned(db, tmp_path)
    await index_document(db, document)
    assert document.needs_ocr
    assert document.search_config == "simple"


async def test_broken_file_is_marked_failed(db: AsyncSession, tmp_path: Path) -> None:
    (tmp_path / "broken.pdf").write_bytes(b"this is not a pdf")
    [document] = await scanned(db, tmp_path)
    await index_document(db, document)
    assert document.status == DocumentStatus.FAILED
    assert document.error


def extracting(monkeypatch: pytest.MonkeyPatch, page: str) -> None:
    extracted = ExtractedDocument(pages=[page], title=None, author=None)
    monkeypatch.setattr("folianto.indexing.extract", lambda path: extracted)


async def test_page_with_more_text_than_the_index_takes(
    db: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_pdf(tmp_path / "table.pdf", ["x"])
    [document] = await scanned(db, tmp_path)
    numbers = "ü" + " ".join(f"n{number:x}" for number in range(400_000))
    extracting(monkeypatch, numbers)
    await index_document(db, document)
    assert document.status == DocumentStatus.INDEXED
    page = await db.scalar(select(Page))
    assert page is not None
    assert page.text == numbers


async def test_text_the_database_refuses(
    db: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_pdf(tmp_path / "odd.pdf", ["x"])
    [document] = await scanned(db, tmp_path)
    await index_document(db, document)
    monkeypatch.setattr("folianto.indexing.MAX_SEARCHED_BYTES", 10_000_000)
    extracting(monkeypatch, " ".join(f"n{number:x}" for number in range(400_000)))
    await index_document(db, document)
    await db.commit()
    assert document.status == DocumentStatus.FAILED
    assert "too long for tsvector" in (document.error or "")
    assert await db.scalar(select(func.count()).select_from(Page)) == 1


async def test_database_problems_are_not_blamed_on_the_document(
    db: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_pdf(tmp_path / "good.pdf", ["x"])
    [document] = await scanned(db, tmp_path)
    monkeypatch.setattr("folianto.indexing.INSERT_PAGE", text("SELECT missing_function()"))
    with pytest.raises(DBAPIError):
        await index_document(db, document)


async def test_failed_documents_wait_for_a_new_file(db: AsyncSession, tmp_path: Path) -> None:
    (tmp_path / "broken.pdf").write_bytes(b"this is not a pdf")
    [document] = await scanned(db, tmp_path)
    await index_document(db, document)
    folder = document.folder
    assert (await scan_folder(db, folder)).to_index == []
    assert (await scan_folder(db, folder, retry_failed=True)).to_index == [document.id]

    await index_document(db, document)
    (tmp_path / "broken.pdf").write_bytes(b"this is not a pdf either")
    assert (await scan_folder(db, folder)).to_index == [document.id]


async def test_unreadable_files_are_tried_again(db: AsyncSession, tmp_path: Path) -> None:
    make_pdf(tmp_path / "manual.pdf", ["x"])
    [document] = await scanned(db, tmp_path)
    (tmp_path / "manual.pdf").rename(tmp_path / "away")
    await index_document(db, document)
    assert document.status == DocumentStatus.FAILED
    assert "No such file" in (document.error or "")
    (tmp_path / "away").rename(tmp_path / "manual.pdf")
    assert (await scan_folder(db, document.folder)).to_index == [document.id]
