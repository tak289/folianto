from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import libraries
from folianto.indexing import index_document
from folianto.models import Document, DocumentStatus, Page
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
