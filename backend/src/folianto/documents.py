"""Reading documents and their indexed text, with the access rules applied."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import libraries
from folianto.models import Document, Library, LibraryFolder, Page, User


async def with_libraries(db: AsyncSession, ids: list[int]) -> dict[int, tuple[Document, Library]]:
    """Load documents together with their library, keyed by document id."""
    rows = await db.execute(
        select(Document, Library)
        .join(LibraryFolder, LibraryFolder.id == Document.folder_id)
        .join(Library, Library.id == LibraryFolder.library_id)
        .where(Document.id.in_(ids))
    )
    return {doc.id: (doc, library) for doc, library in rows}


async def readable_document(db: AsyncSession, user: User, document_id: int) -> Document | None:
    """The document if the user may read it, else None (whether it exists stays hidden)."""
    document = await db.get(Document, document_id)
    if document is None or not await libraries.can_read(db, user, document.folder.library_id):
        return None
    return document


async def page_texts(
    db: AsyncSession, document_id: int, first: int, last: int
) -> list[tuple[int, str]]:
    """The extracted text of pages ``first`` to ``last`` (inclusive), in page order."""
    rows = await db.execute(
        select(Page.number, Page.text)
        .where(Page.document_id == document_id, Page.number.between(first, last))
        .order_by(Page.number)
    )
    return [(number, text) for number, text in rows]
