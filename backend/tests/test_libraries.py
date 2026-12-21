import os
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import accounts, libraries
from folianto.models import Group, LibraryFolder


def test_validate_folder(tmp_path: Path) -> None:
    assert libraries.validate_folder(f"{tmp_path}/sub/..") == str(tmp_path)


@pytest.mark.parametrize(
    ("path", "message"),
    [("relative/path", "absolute"), ("/does/not/exist", "does not exist")],
)
def test_validate_folder_rejects(path: str, message: str) -> None:
    with pytest.raises(libraries.LibraryError, match=message):
        libraries.validate_folder(path)


def test_validate_folder_rejects_unreadable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(os, "access", lambda *args: False)
    with pytest.raises(libraries.LibraryError, match="not readable"):
        libraries.validate_folder(str(tmp_path))


def test_resolve_document_path(tmp_path: Path) -> None:
    (tmp_path / "a.pdf").write_bytes(b"")
    assert libraries.resolve_document_path(str(tmp_path), "a.pdf") == tmp_path / "a.pdf"


def test_resolve_document_path_refuses_escape(tmp_path: Path) -> None:
    (tmp_path / "lib").mkdir()
    (tmp_path / "lib" / "link.pdf").symlink_to(tmp_path / "secret.pdf")
    for relative in ("../secret.pdf", "link.pdf"):
        with pytest.raises(libraries.LibraryError, match="escapes"):
            libraries.resolve_document_path(str(tmp_path / "lib"), relative)


async def test_save_library_create_and_update(db: AsyncSession, tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    group = Group(name="family", description="")
    db.add(group)
    await db.flush()
    library = await libraries.save_library(
        db,
        None,
        name=" Manuals ",
        description="d",
        folders=[str(tmp_path / "a")] * 2,
        group_ids=[group.id],
    )
    assert library.name == "Manuals"
    assert [f.path for f in library.folders] == [str(tmp_path / "a")]
    first_folder = library.folders[0]

    await libraries.save_library(
        db,
        library,
        name="Manuals",
        description="",
        group_ids=[],
        folders=[str(tmp_path / "a"), str(tmp_path / "b")],
    )
    assert [f.path for f in library.folders] == [str(tmp_path / "a"), str(tmp_path / "b")]
    assert library.folders[0] is first_folder
    assert library.groups == []


async def test_save_library_rejects_invalid(db: AsyncSession, tmp_path: Path) -> None:
    await libraries.save_library(
        db, None, name="A", description="", folders=[str(tmp_path)], group_ids=[]
    )
    with pytest.raises(libraries.LibraryError, match="already exists"):
        await libraries.save_library(
            db, None, name="A", description="", folders=[str(tmp_path)], group_ids=[]
        )
    with pytest.raises(libraries.LibraryError, match="at least one folder"):
        await libraries.save_library(db, None, name="B", description="", folders=[], group_ids=[])
    with pytest.raises(libraries.LibraryError, match="unknown group"):
        await libraries.save_library(
            db, None, name="B", description="", folders=[str(tmp_path)], group_ids=[42]
        )


async def test_readable_libraries_follow_groups(db: AsyncSession, tmp_path: Path) -> None:
    family = Group(name="family", description="")
    db.add(family)
    await db.flush()
    shared = await libraries.save_library(
        db, None, name="Shared", description="", folders=[str(tmp_path)], group_ids=[family.id]
    )
    private = await libraries.save_library(
        db, None, name="Private", description="", folders=[str(tmp_path)], group_ids=[]
    )
    admin = await accounts.create_user(db, "admin", "password1", is_admin=True)
    member = await accounts.create_user(db, "member", "password1", groups=[family])
    outsider = await accounts.create_user(db, "outsider", "password1")

    assert await libraries.readable_library_ids(db, admin) == sorted([shared.id, private.id])
    assert await libraries.readable_library_ids(db, member) == [shared.id]
    assert await libraries.readable_library_ids(db, outsider) == []
    assert await libraries.can_read(db, member, shared.id)
    assert not await libraries.can_read(db, member, private.id)
    assert [lib.name for lib in await libraries.list_libraries(db, [shared.id, private.id])] == [
        "Private",
        "Shared",
    ]
    assert await libraries.document_counts(db, [shared.id]) == {}
    assert isinstance(shared.folders[0], LibraryFolder)
