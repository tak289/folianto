"""Libraries: named sets of folders that groups of users may read."""

import logging
import os
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto.models import (
    Document,
    Group,
    Library,
    LibraryFolder,
    User,
    library_groups,
    user_groups,
)

log = logging.getLogger(__name__)


class LibraryError(Exception):
    """Invalid library definition (duplicate name, unusable folder, ...)."""


def validate_folder(path: str) -> str:
    """Return the normalized absolute path of a readable folder, or raise LibraryError."""
    if not os.path.isabs(path):
        raise LibraryError(f"folder must be an absolute path: {path!r}")
    normalized = os.path.normpath(path)
    if not os.path.isdir(normalized):
        raise LibraryError(f"folder does not exist: {normalized!r}")
    if not os.access(normalized, os.R_OK | os.X_OK):
        raise LibraryError(f"folder is not readable: {normalized!r}")
    return normalized


async def readable_library_ids(db: AsyncSession, user: User) -> list[int]:
    """Return the ids of all libraries ``user`` may read (all of them for administrators)."""
    if user.is_admin:
        query = select(Library.id)
    else:
        query = (
            select(library_groups.c.library_id)
            .join(user_groups, user_groups.c.group_id == library_groups.c.group_id)
            .where(user_groups.c.user_id == user.id)
            .distinct()
        )
    return sorted((await db.scalars(query)).all())


async def can_read(db: AsyncSession, user: User, library_id: int) -> bool:
    return library_id in await readable_library_ids(db, user)


async def list_libraries(db: AsyncSession, ids: list[int]) -> list[Library]:
    return list(
        (await db.scalars(select(Library).where(Library.id.in_(ids)).order_by(Library.name))).all()
    )


async def document_counts(db: AsyncSession, ids: list[int]) -> dict[int, int]:
    """Return the number of documents per library id."""
    rows = await db.execute(
        select(LibraryFolder.library_id, func.count(Document.id))
        .join(Document, Document.folder_id == LibraryFolder.id)
        .where(LibraryFolder.library_id.in_(ids))
        .group_by(LibraryFolder.library_id)
    )
    return {library_id: count for library_id, count in rows}


async def save_library(
    db: AsyncSession,
    library: Library | None,
    *,
    name: str,
    description: str,
    folders: list[str],
    group_ids: list[int],
) -> Library:
    """Create (``library`` is None) or update a library with its folders and groups."""
    name = name.strip()
    duplicate = await db.scalar(select(Library).where(Library.name == name))
    if duplicate is not None and duplicate is not library:
        raise LibraryError(f"library {name!r} already exists")
    paths = sorted({validate_folder(path) for path in folders})
    if not paths:
        raise LibraryError("a library needs at least one folder")
    groups = list((await db.scalars(select(Group).where(Group.id.in_(group_ids)))).all())
    if len(groups) != len(set(group_ids)):
        raise LibraryError("unknown group")

    if library is None:
        library = Library(name=name, description=description, folders=[], groups=[])
        db.add(library)
    library.name, library.description, library.groups = name, description, groups
    existing = {folder.path: folder for folder in library.folders}
    library.folders = [existing.get(path) or LibraryFolder(path=path) for path in paths]
    await db.flush()
    log.info("library saved", extra={"library": name, "folders": paths})
    return library


def resolve_document_path(folder_path: str, relative_path: str) -> Path:
    """Return the file of a document, refusing anything outside its folder (e.g. symlinks)."""
    root = Path(folder_path).resolve()
    path = (root / relative_path).resolve()
    if not path.is_relative_to(root):
        raise LibraryError(f"path escapes its library folder: {relative_path!r}")
    return path
