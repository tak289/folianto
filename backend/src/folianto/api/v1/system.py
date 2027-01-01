"""System endpoints: liveness and status information."""

from fastapi import APIRouter
from sqlalchemy import func, select

from folianto import __version__, accounts
from folianto.api.v1.deps import Db
from folianto.api.v1.schemas import Health, SystemInfo
from folianto.config import get_settings
from folianto.db import server_version
from folianto.models import Document, DocumentStatus

router = APIRouter(tags=["system"])


@router.get("/health")
async def health() -> Health:
    """Liveness probe. Does not touch the database."""
    return Health(status="ok")


@router.get("/info")
async def info(db: Db) -> SystemInfo:
    """Version and status, also for the about page. Contains no private data."""
    pending = await db.scalar(
        select(func.count(Document.id)).where(Document.status == DocumentStatus.PENDING)
    )
    return SystemInfo(
        version=__version__,
        database=f"PostgreSQL {await server_version(db)}",
        setup_required=not await accounts.setup_completed(db),
        ldap_enabled=get_settings().ldap_enabled,
        oauth_enabled=get_settings().oauth_enabled,
        documents=await db.scalar(select(func.count(Document.id))) or 0,
        documents_pending=pending or 0,
    )
