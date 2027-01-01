"""Libraries: list for readers, manage for administrators."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from folianto import jobs, libraries
from folianto.api.v1.deps import AdminUser, CurrentUser, Db
from folianto.api.v1.schemas import FolderOut, GroupRef, LibraryIn, LibraryOut, ScanQueued, problems
from folianto.api.v1.users import get_or_404
from folianto.models import Library

router = APIRouter(tags=["libraries"])

NOT_FOUND = problems(404)
INVALID = problems(409)
NOT_FOUND_OR_INVALID = problems(404, 409)


def library_out(library: Library, count: int, *, admin: bool) -> LibraryOut:
    return LibraryOut(
        id=library.id,
        name=library.name,
        description=library.description,
        kind=library.kind.value,
        document_count=count,
        folders=[FolderOut.model_validate(f) for f in library.folders] if admin else None,
        groups=[GroupRef.model_validate(g) for g in library.groups] if admin else None,
    )


@router.get("/libraries")
async def list_libraries(user: CurrentUser, db: Db) -> list[LibraryOut]:
    """The libraries the user may read (all for administrators)."""
    ids = await libraries.readable_library_ids(db, user)
    counts = await libraries.document_counts(db, ids)
    return [
        library_out(library, counts.get(library.id, 0), admin=user.is_admin)
        for library in await libraries.list_libraries(db, ids)
    ]


@router.post("/libraries", status_code=status.HTTP_201_CREATED, responses=INVALID)
async def create_library(body: LibraryIn, _: AdminUser, db: Db) -> LibraryOut:
    """Create a library and start scanning its folders."""
    try:
        library = await libraries.save_library(db, None, **body.model_dump())
    except libraries.LibraryError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    await db.commit()
    await jobs.defer_scan(library.id)
    return library_out(library, 0, admin=True)


@router.put("/libraries/{library_id}", responses=NOT_FOUND_OR_INVALID)
async def update_library(library_id: int, body: LibraryIn, _: AdminUser, db: Db) -> LibraryOut:
    """Change a library. Removed folders drop their documents; new ones are scanned."""
    library = await get_or_404(db, Library, library_id)
    try:
        await libraries.save_library(db, library, **body.model_dump())
    except libraries.LibraryError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error
    await db.commit()
    await jobs.defer_scan(library.id)
    counts = await libraries.document_counts(db, [library.id])
    return library_out(library, counts.get(library.id, 0), admin=True)


@router.delete(
    "/libraries/{library_id}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND
)
async def delete_library(library_id: int, _: AdminUser, db: Db) -> None:
    """Delete a library with its index. The folders and files are not touched."""
    await db.delete(await get_or_404(db, Library, library_id))
    await db.commit()


@router.post("/libraries/{library_id}/scan", responses=NOT_FOUND)
async def scan_library(
    library_id: int,
    _: AdminUser,
    db: Db,
    allow_empty: Annotated[
        bool, Query(description="Remove the documents of folders that are now empty.")
    ] = False,
    retry_failed: Annotated[
        bool, Query(description="Try documents again whose content could not be indexed.")
    ] = False,
) -> ScanQueued:
    """Queue a scan of the library's folders for new, changed and removed documents."""
    await get_or_404(db, Library, library_id)
    return ScanQueued(
        queued=await jobs.defer_scan(library_id, allow_empty=allow_empty, retry_failed=retry_failed)
    )
