import os
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import libraries
from folianto.models import Document, DocumentStatus, LibraryFolder
from folianto.scanner import (
    FolderUnavailableError,
    Listing,
    ScanResult,
    _describe,
    list_documents,
    scan_folder,
)
from tests.helpers import make_pdf


def test_list_documents_finds_only_visible_pdfs(tmp_path: Path) -> None:
    make_pdf(tmp_path / "b.PDF", ["x"])
    make_pdf(tmp_path / "sub" / "a.pdf", ["x"])
    make_pdf(tmp_path / ".hidden" / "c.pdf", ["x"])
    make_pdf(tmp_path / ".d.pdf", ["x"])
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / "link.pdf").symlink_to(tmp_path / "b.PDF")
    found = list_documents(str(tmp_path)).files
    assert [f.relative_path for f in found] == ["b.PDF", "sub/a.pdf"]
    assert found[0].size == (tmp_path / "b.PDF").stat().st_size
    assert found[0].mtime.tzinfo is UTC


def test_list_documents_needs_the_folder(tmp_path: Path) -> None:
    with pytest.raises(FolderUnavailableError, match="cannot read the folder: No such file"):
        list_documents(str(tmp_path / "missing"))


def deny(monkeypatch: pytest.MonkeyPatch, *paths: Path) -> None:
    """Make folders and files unreadable, also for root."""
    original_scandir, original_stat = os.scandir, Path.stat

    def scandir(path: str) -> object:
        if Path(path) in paths:
            raise PermissionError(13, "Permission denied", path)
        return original_scandir(path)

    def stat(self: Path, **kwargs: bool) -> os.stat_result:
        if self in paths:
            raise PermissionError(13, "Permission denied", str(self))
        return original_stat(self, **kwargs)

    monkeypatch.setattr(os, "scandir", scandir)
    monkeypatch.setattr(Path, "stat", stat)


def test_list_documents_reports_what_it_cannot_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    make_pdf(tmp_path / "a.pdf", ["x"])
    make_pdf(tmp_path / "b.pdf", ["x"])
    make_pdf(tmp_path / "sub" / "c.pdf", ["x"])
    deny(monkeypatch, tmp_path / "a.pdf", tmp_path / "sub")
    listing = list_documents(str(tmp_path))
    assert [f.relative_path for f in listing.files] == ["b.pdf"]
    assert listing.unreadable == ["a.pdf", "sub"]
    assert "cannot read" in caplog.text


def test_list_documents_skips_files_that_vanish(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_pdf(tmp_path / "a.pdf", ["x"])

    def broken_stat(self: Path, **kwargs: object) -> os.stat_result:
        raise FileNotFoundError(2, "gone")

    monkeypatch.setattr(Path, "stat", broken_stat)
    assert list_documents(str(tmp_path)) == Listing()


@pytest.fixture
async def scanned(db: AsyncSession, tmp_path: Path) -> LibraryFolder:
    """A folder with the documents a.pdf and sub/b.pdf that has been scanned."""
    root = tmp_path / "library"
    make_pdf(root / "a.pdf", ["x"])
    make_pdf(root / "sub" / "b.pdf", ["x"])
    library = await libraries.save_library(
        db, None, name="L", description="", folders=[str(root)], group_ids=[]
    )
    assert (await scan_folder(db, library.folders[0])).added == 2
    return library.folders[0]


async def paths(db: AsyncSession) -> list[str]:
    return sorted(await db.scalars(select(Document.relative_path)))


async def test_missing_folder_keeps_its_documents(db: AsyncSession, scanned: LibraryFolder) -> None:
    last_scan = scanned.last_scan_at
    shutil.move(scanned.path, f"{scanned.path}-elsewhere")
    assert await scan_folder(db, scanned, allow_empty=True) == ScanResult()
    assert await paths(db) == ["a.pdf", "sub/b.pdf"]
    assert scanned.scan_problem == "cannot read the folder: No such file or directory"
    assert scanned.scan_needs_confirmation is False
    assert scanned.last_scan_at == last_scan


async def test_empty_folder_needs_confirmation(db: AsyncSession, scanned: LibraryFolder) -> None:
    shutil.rmtree(scanned.path)
    os.mkdir(scanned.path)
    assert await scan_folder(db, scanned) == ScanResult()
    assert await paths(db) == ["a.pdf", "sub/b.pdf"]
    assert scanned.scan_problem == "the folder is empty, but had 2 documents; is it mounted?"
    assert scanned.scan_needs_confirmation is True

    assert (await scan_folder(db, scanned, allow_empty=True)).removed == 2
    assert await paths(db) == []
    await scan_folder(db, scanned)  # still empty: nothing to lose any more
    assert scanned.scan_problem is None


async def test_unreadable_parts_keep_their_documents(
    db: AsyncSession, scanned: LibraryFolder, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(scanned.path)
    (root / "a.pdf").unlink()
    deny(monkeypatch, root / "sub")
    assert (await scan_folder(db, scanned)).removed == 1
    assert await paths(db) == ["sub/b.pdf"]
    assert scanned.scan_problem == "cannot read: sub"


async def test_files_that_cannot_be_stored_do_not_stop_the_scan(
    db: AsyncSession, scanned: LibraryFolder
) -> None:
    root = os.fsencode(scanned.path)
    for name in (b"Ger\xe4t.pdf", b"new.pdf"):
        shutil.copy(os.path.join(root, b"a.pdf"), os.path.join(root, name))
    result = await scan_folder(db, scanned)
    assert (result.added, result.removed) == (1, 0)
    assert await paths(db) == ["a.pdf", "new.pdf", "sub/b.pdf"]
    assert scanned.scan_problem == (
        "not indexed because the file name is not valid UTF-8 or the date is invalid: Ger\\xe4t.pdf"
    )


def test_list_documents_skips_invalid_dates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make_pdf(tmp_path / "a.pdf", ["x"])
    far_future = os.stat_result((0o100644, 0, 0, 1, 0, 0, 5, 0, 2**60, 0))
    monkeypatch.setattr(Path, "stat", lambda self, **kwargs: far_future)
    assert list_documents(str(tmp_path)) == Listing(unsupported=["a.pdf"])


def test_describe_names_a_few_examples() -> None:
    listing = Listing(unreadable=[str(n) for n in range(7)], unsupported=["x"])
    description = _describe(listing)
    assert description is not None
    assert description.startswith("cannot read: 0, 1, 2, 3, 4 and 2 more; not indexed because")


async def test_scan_folder_tracks_changes(db: AsyncSession, tmp_path: Path) -> None:
    library = await libraries.save_library(
        db, None, name="L", description="", folders=[str(tmp_path)], group_ids=[]
    )
    folder = library.folders[0]
    make_pdf(tmp_path / "keep.pdf", ["x"])
    make_pdf(tmp_path / "change.pdf", ["x"])
    make_pdf(tmp_path / "remove.pdf", ["x"])

    first = await scan_folder(db, folder)
    assert (first.added, first.changed, first.removed, len(first.to_index)) == (3, 0, 0, 3)
    for doc in await db.scalars(select(Document)):
        doc.status = DocumentStatus.INDEXED
    await db.flush()

    make_pdf(tmp_path / "change.pdf", ["x", "y"])
    (tmp_path / "remove.pdf").unlink()
    make_pdf(tmp_path / "new.pdf", ["x"])
    second = await scan_folder(db, folder)
    assert (second.added, second.changed, second.removed, second.unchanged) == (1, 1, 1, 1)
    paths = sorted(d.relative_path for d in await db.scalars(select(Document)))
    assert paths == ["change.pdf", "keep.pdf", "new.pdf"]
    assert folder.last_scan_at is not None
    assert folder.last_scan_at <= datetime.now(UTC)
