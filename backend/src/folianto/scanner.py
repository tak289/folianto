"""Read-only scanner: finds new, changed and removed documents in library folders."""

import asyncio
import logging
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from stat import S_ISLNK

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto.models import Document, DocumentStatus, LibraryFolder

log = logging.getLogger(__name__)

SUPPORTED_SUFFIXES = {".pdf"}
MAX_EXAMPLES = 5  # paths named in a problem report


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


class FolderUnavailableError(Exception):
    """The library folder cannot be read, for example because its share is not mounted."""


@dataclass
class Listing:
    """The supported documents in a folder, and what could not be looked at."""

    files: list[FoundFile] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)  # relative paths of folders and files
    unsupported: list[str] = field(default_factory=list)  # files that cannot be stored, see below


def list_documents(root: str) -> Listing:
    """List the supported documents below ``root``; hidden files and folders are skipped.

    Symbolic links are not followed, so a scan never leaves the folder. Raises
    :class:`FolderUnavailableError` if ``root`` itself cannot be read.
    """
    listing = Listing()

    def on_error(error: OSError) -> None:
        if error.filename == root:
            raise FolderUnavailableError(f"cannot read the folder: {error.strerror}") from error
        _unreadable(listing, root, Path(error.filename), error)

    for directory, subdirs, files in os.walk(root, onerror=on_error):
        subdirs[:] = sorted(d for d in subdirs if not d.startswith("."))
        for name in sorted(files):
            path = Path(directory, name)
            if name.startswith(".") or path.suffix.lower() not in SUPPORTED_SUFFIXES:
                continue
            try:
                stat = path.stat(follow_symlinks=False)
            except OSError as error:
                _unreadable(listing, root, path, error)
                continue
            if S_ISLNK(stat.st_mode):
                continue
            relative_path = str(path.relative_to(root))
            try:
                # The database stores text, so the name has to be valid UTF-8. The date of a
                # damaged file can be outside the range of datetime.
                relative_path.encode()
                mtime = datetime.fromtimestamp(stat.st_mtime, UTC)
            except (ValueError, OverflowError, OSError) as error:
                log.warning(
                    "cannot index file", extra={"path": printable(str(path)), "error": str(error)}
                )
                listing.unsupported.append(relative_path)
                continue
            listing.files.append(FoundFile(relative_path, stat.st_size, mtime))
    return listing


def printable(path: str) -> str:
    """``path`` with bytes that are not valid UTF-8 written as ``\\xe4``."""
    return os.fsencode(path).decode(errors="backslashreplace")


def _unreadable(listing: Listing, root: str, path: Path, error: OSError) -> None:
    """Remember what could not be read, unless it was deleted during the scan."""
    log.warning("cannot read", extra={"path": printable(str(path)), "error": str(error)})
    if not isinstance(error, FileNotFoundError):
        listing.unreadable.append(str(path.relative_to(root)))


async def scan_folder(
    db: AsyncSession,
    folder: LibraryFolder,
    *,
    allow_empty: bool = False,
    retry_failed: bool = False,
) -> ScanResult:
    """Synchronize the documents of one folder with the file system.

    New and changed files are (re)set to pending and returned in ``to_index``; documents whose
    file disappeared are deleted together with their extracted text. That text can be expensive
    (OCR), so nothing is deleted when the folder cannot be read or is suddenly empty, as it is
    when a network share is not mounted. ``allow_empty`` confirms that it was emptied on purpose.
    The problem is stored on the folder for the administrators.

    Documents whose content could not be indexed are left alone until their file changes, unless
    ``retry_failed`` is set.
    """
    result = ScanResult()
    known = {
        doc.relative_path: doc
        for doc in (await db.scalars(select(Document).where(Document.folder_id == folder.id)))
    }
    folder.scan_needs_confirmation = False
    try:
        listing = await asyncio.to_thread(list_documents, folder.path)
    except FolderUnavailableError as error:
        return await _not_scanned(db, folder, str(error))
    if known and listing == Listing() and not allow_empty:
        folder.scan_needs_confirmation = True
        return await _not_scanned(
            db, folder, f"the folder is empty, but had {len(known)} documents; is it mounted?"
        )
    seen: set[str] = set()
    for found in listing.files:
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
            or doc.status == DocumentStatus.PENDING
            or (doc.status == DocumentStatus.FAILED and (retry_failed or doc.sha256 is None))
        ):
            doc.size, doc.mtime, doc.status = found.size, found.mtime, DocumentStatus.PENDING
            result.changed += 1
        else:
            result.unchanged += 1
            continue
        await db.flush()
        result.to_index.append(doc.id)

    gone = [
        doc.id
        for path, doc in known.items()
        if path not in seen and not _is_below(path, listing.unreadable)
    ]
    if gone:
        await db.execute(delete(Document).where(Document.id.in_(gone)))
        result.removed = len(gone)
    folder.last_scan_at = datetime.now(UTC)
    folder.scan_problem = _describe(listing)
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


async def _not_scanned(db: AsyncSession, folder: LibraryFolder, problem: str) -> ScanResult:
    """Keep the documents of a folder that could not be scanned, and say why."""
    log.error("folder not scanned", extra={"folder": folder.path, "problem": problem})
    folder.scan_problem = problem
    await db.flush()
    return ScanResult()


def _is_below(path: str, parents: list[str]) -> bool:
    """Whether ``path`` is one of ``parents`` or inside one of them."""
    return any(path == parent or path.startswith(f"{parent}{os.sep}") for parent in parents)


def _describe(listing: Listing) -> str | None:
    """The problems of a scan that was otherwise complete, for the administrators."""
    problems = [
        _examples("cannot read", listing.unreadable),
        _examples(
            "not indexed because the file name is not valid UTF-8 or the date is invalid",
            listing.unsupported,
        ),
    ]
    return "; ".join(problem for problem in problems if problem) or None


def _examples(problem: str, paths: list[str]) -> str | None:
    if not paths:
        return None
    more = len(paths) - MAX_EXAMPLES
    examples = ", ".join(printable(path) for path in paths[:MAX_EXAMPLES])
    return f"{problem}: {examples}" + (f" and {more} more" if more > 0 else "")
