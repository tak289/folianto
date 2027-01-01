"""System endpoints: liveness and status information."""

from fastapi import APIRouter
from sqlalchemy import func, select

from folianto import __version__, libraries
from folianto.api.v1.deps import CurrentUser, Db
from folianto.api.v1.schemas import Health, SystemInfo, problems
from folianto.config import get_settings
from folianto.db import server_version
from folianto.models import Document, DocumentStatus, LibraryFolder

router = APIRouter(tags=["system"])


@router.get("/health")
async def health() -> Health:
    """Liveness probe. Does not touch the database."""
    return Health(status="ok")


@router.get("/info", responses=problems(401))
async def info(user: CurrentUser, db: Db) -> SystemInfo:
    """Versions and status, for the about page. Counts the documents the user may read.

    Only for users who are logged in: versions help attackers to choose their tools.
    """
    readable = (
        select(func.count(Document.id))
        .join(LibraryFolder, LibraryFolder.id == Document.folder_id)
        .where(LibraryFolder.library_id.in_(await libraries.readable_library_ids(db, user)))
    )
    pending = await db.scalar(readable.where(Document.status == DocumentStatus.PENDING))
    return SystemInfo(
        version=__version__,
        database=f"PostgreSQL {await server_version(db)}",
        ldap_enabled=get_settings().ldap_enabled,
        oauth_enabled=get_settings().oauth_enabled,
        documents=await db.scalar(readable) or 0,
        documents_pending=pending or 0,
    )
