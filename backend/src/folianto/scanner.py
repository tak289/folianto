"""Read-only scanner: finds new, changed and removed documents in library folders."""

import logging
import os
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto.models import Document, DocumentStatus, LibraryFolder

log = logging.getLogger(__name__)

SUPPORTED_SUFFIXES = {".pdf"}


@dataclass(frozen=True)
class FoundFile:
    relative_path: str
    size: int
    mtime: datetime


@dataclass
class ScanResult:
    added: int = 0
    changed: int = 0
    removed: int = 0
    unchanged: int = 0
    to_index: list[int] = field(default_factory=list)


def walk_documents(root: str) -> Iterator[FoundFile]:
    """Yield supported documents below ``root``; hidden files and folders are skipped.

    Symbolic links are not followed, so a scan never leaves the folder.
    """
    for directory, subdirs, files in os.walk(root, onerror=_log_walk_error):
        subdirs[:] = sorted(d for d in subdirs if not d.startswith("."))
        for name in sorted(files):
            path = Path(directory, name)
            if name.startswith(".") or path.suffix.lower() not in SUPPORTED_SUFFIXES:
                continue
            try:
                stat = path.stat(follow_symlinks=False)
            except OSError as error:
                log.warning("cannot read file", extra={"path": str(path), "error": str(error)})
                continue
            if not path.is_symlink():
                yield FoundFile(
                    relative_path=str(path.relative_to(root)),
                    size=stat.st_size,
                    mtime=datetime.fromtimestamp(stat.st_mtime, UTC),
                )


def _log_walk_error(error: OSError) -> None:
    log.warning("cannot read folder", extra={"path": error.filename, "error": str(error)})


async def scan_folder(db: AsyncSession, folder: LibraryFolder) -> ScanResult:
    """Synchronize the documents of one folder with the file system.

    New and changed files are (re)set to pending and returned in ``to_index``; documents whose
    file disappeared are deleted together with their extracted text.
    """
    result = ScanResult()
    known = {
        doc.relative_path: doc
        for doc in (await db.scalars(select(Document).where(Document.folder_id == folder.id)))
    }
    seen: set[str] = set()
    for found in walk_documents(folder.path):
        seen.add(found.relative_path)
        doc = known.get(found.relative_path)
        if doc is None:
            doc = Document(
                folder_id=folder.id,
                relative_path=found.relative_path,
                size=found.size,
                mtime=found.mtime,
                status=DocumentStatus.PENDING,
                search_config="simple",
                needs_ocr=False,
            )
            db.add(doc)
            result.added += 1
        elif (
            doc.size != found.size
            or doc.mtime != found.mtime
            or doc.status != DocumentStatus.INDEXED
        ):
            doc.size, doc.mtime, doc.status = found.size, found.mtime, DocumentStatus.PENDING
            result.changed += 1
        else:
            result.unchanged += 1
            continue
        await db.flush()
        result.to_index.append(doc.id)

    gone = [doc.id for path, doc in known.items() if path not in seen]
    if gone:
        await db.execute(delete(Document).where(Document.id.in_(gone)))
        result.removed = len(gone)
    folder.last_scan_at = datetime.now(UTC)
    await db.flush()
    log.info(
        "folder scanned",
        extra={
            "folder": folder.path,
            "added": result.added,
            "changed": result.changed,
            "removed": result.removed,
            "unchanged": result.unchanged,
        },
    )
    return result
