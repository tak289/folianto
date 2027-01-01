"""Documents: browse, metadata, thumbnails and the original file."""

from typing import Annotated

from fastapi import APIRouter, Header, HTTPException, Query, Response
from fastapi import status as http_status
from fastapi.responses import FileResponse
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import documents, libraries, thumbnails
from folianto.api.v1.deps import CurrentUser, Db
from folianto.api.v1.schemas import DocumentOut, DocumentPage, problems
from folianto.models import Document, DocumentStatus, Library, LibraryFolder, User

router = APIRouter(tags=["documents"])

NOT_FOUND = problems(404)


def document_out(document: Document, library: Library) -> DocumentOut:
    return DocumentOut(
        id=document.id,
        library_id=library.id,
        library_name=library.name,
        path=document.relative_path,
        title=document.title,
        metadata_title=document.metadata_title,
        author=document.author,
        page_count=document.page_count,
        size=document.size,
        modified=document.mtime,
        language=document.language,
        status=document.status,
        needs_ocr=document.needs_ocr,
        text_source=document.text_source,
        error=document.error,
        indexed_at=document.indexed_at,
    )


async def documents_out(db: AsyncSession, ids: list[int]) -> dict[int, DocumentOut]:
    """Load documents with their libraries, keyed by id."""
    rows = await documents.with_libraries(db, ids)
    return {doc_id: document_out(doc, library) for doc_id, (doc, library) in rows.items()}


async def readable_document(db: AsyncSession, user: User, document_id: int) -> Document:
    """The document if the user may read it; 404 otherwise (its existence is not revealed)."""
    document = await documents.readable_document(db, user, document_id)
    if document is None:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "document not found")
    return document


@router.get("/documents")
async def list_documents(
    user: CurrentUser,
    db: Db,
    library_id: int | None = None,
    status: Annotated[
        DocumentStatus | None, Query(description="Only documents with this indexing status.")
    ] = None,
    q: Annotated[
        str | None,
        Query(max_length=200, description="Only documents with this in the path, title or author."),
    ] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> DocumentPage:
    """Documents in the readable libraries, sorted by library and path."""
    ids = await libraries.readable_library_ids(db, user)
    if library_id is not None:
        ids = [i for i in ids if i == library_id]
    query = (
        select(Document, Library)
        .join(LibraryFolder, LibraryFolder.id == Document.folder_id)
        .join(Library, Library.id == LibraryFolder.library_id)
        .where(Library.id.in_(ids))
    )
    if status is not None:
        query = query.where(Document.status == status)
    if q and q.strip():
        columns = (Document.relative_path, Document.metadata_title, Document.author)
        query = query.where(or_(*(c.icontains(q.strip(), autoescape=True) for c in columns)))
    total = await db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await db.execute(
        query.order_by(Library.name, Document.relative_path).offset(offset).limit(limit)
    )
    return DocumentPage(items=[document_out(d, lib) for d, lib in rows], total=total)


@router.get("/documents/{document_id}", responses=NOT_FOUND)
async def get_document(document_id: int, user: CurrentUser, db: Db) -> DocumentOut:
    document = await readable_document(db, user, document_id)
    return (await documents_out(db, [document.id]))[document.id]


@router.get(
    "/documents/{document_id}/file",
    response_class=FileResponse,
    responses={200: {"content": {"application/pdf": {}}}, **NOT_FOUND},
)
async def get_document_file(document_id: int, user: CurrentUser, db: Db) -> FileResponse:
    """The original file, read-only. Supports HTTP range requests."""
    document = await readable_document(db, user, document_id)
    try:
        path = libraries.resolve_document_path(document.folder.path, document.relative_path)
    except libraries.LibraryError as error:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "document not found") from error
    if not path.is_file():
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "file no longer exists")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=path.name,
        content_disposition_type="inline",
    )


@router.get(
    "/documents/{document_id}/thumbnail",
    response_class=Response,
    responses={
        200: {"content": {"image/jpeg": {}}},
        304: {"description": "Not modified"},
        **NOT_FOUND,
    },
)
async def get_document_thumbnail(
    document_id: int,
    user: CurrentUser,
    db: Db,
    if_none_match: Annotated[str | None, Header()] = None,
) -> Response:
    """A JPEG of the first page, 240 pixels wide. Rendered on first request if missing."""
    document = await readable_document(db, user, document_id)
    image = await thumbnails.thumbnail(db, document)
    if image is None:
        raise HTTPException(http_status.HTTP_404_NOT_FOUND, "no thumbnail")
    await db.commit()
    etag = f'"{image.sha256 or image.document_id}"'
    headers = {"ETag": etag, "Cache-Control": "private, max-age=86400"}
    if if_none_match == etag:
        return Response(status_code=http_status.HTTP_304_NOT_MODIFIED, headers=headers)
    return Response(image.image, media_type="image/jpeg", headers=headers)
