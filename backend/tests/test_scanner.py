import os
from datetime import UTC, datetime
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import libraries
from folianto.models import Document, DocumentStatus
from folianto.scanner import scan_folder, walk_documents
from tests.helpers import make_pdf


def test_walk_documents_finds_only_visible_pdfs(tmp_path: Path) -> None:
    make_pdf(tmp_path / "b.PDF", ["x"])
    make_pdf(tmp_path / "sub" / "a.pdf", ["x"])
    make_pdf(tmp_path / ".hidden" / "c.pdf", ["x"])
    make_pdf(tmp_path / ".d.pdf", ["x"])
    (tmp_path / "notes.txt").write_text("x")
    (tmp_path / "link.pdf").symlink_to(tmp_path / "b.PDF")
    found = list(walk_documents(str(tmp_path)))
    assert [f.relative_path for f in found] == ["b.PDF", "sub/a.pdf"]
    assert found[0].size == (tmp_path / "b.PDF").stat().st_size
    assert found[0].mtime.tzinfo is UTC


def test_walk_documents_logs_unreadable(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    list(walk_documents(str(tmp_path / "missing")))
    assert "cannot read folder" in caplog.text


def test_walk_documents_skips_files_that_vanish(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    make_pdf(tmp_path / "a.pdf", ["x"])

    def broken_stat(self: Path, **kwargs: object) -> os.stat_result:
        raise OSError("gone")

    monkeypatch.setattr(Path, "stat", broken_stat)
    assert list(walk_documents(str(tmp_path))) == []
    assert "cannot read file" in caplog.text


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
