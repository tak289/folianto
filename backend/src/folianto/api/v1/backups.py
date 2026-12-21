"""Database backups, for administrators in the web interface."""

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse

from folianto import backups, jobs
from folianto.api.v1.deps import AdminUser, Db
from folianto.api.v1.schemas import (
    BackupOut,
    BackupOverview,
    BackupQueued,
    BackupSchedule,
    problems,
)
from folianto.config import get_settings

router = APIRouter(tags=["backups"])

NOT_FOUND = problems(404)


@router.get("/backups")
async def list_backups(_: AdminUser, db: Db) -> BackupOverview:
    """The backups in the backup directory, newest first, and the backup schedule."""
    directory = get_settings().backup_dir
    state = backups.read_status(directory)
    return BackupOverview(
        directory=str(directory),
        schedule=BackupSchedule.model_validate(await backups.get_schedule(db)),
        running=backups.in_progress(directory),
        last_attempt=state.last_attempt,
        last_success=state.last_success,
        last_error=state.last_error,
        backups=[BackupOut.model_validate(b) for b in backups.list_backups(directory)],
    )


@router.put("/backups/schedule")
async def save_schedule(body: BackupSchedule, _: AdminUser, db: Db) -> BackupSchedule:
    """Set when the worker makes backups by itself (off by default)."""
    await backups.save_schedule(db, backups.Schedule(**body.model_dump()))
    await db.commit()
    return body


@router.post("/backups", status_code=status.HTTP_202_ACCEPTED)
async def create_backup(_: AdminUser) -> BackupQueued:
    """Queue a backup of the database; the job worker writes it."""
    return BackupQueued(queued=await jobs.defer_backup())


@router.get(
    "/backups/{name}",
    response_class=FileResponse,
    responses={200: {"content": {"application/octet-stream": {}}}, **NOT_FOUND},
)
async def download_backup(name: str, _: AdminUser) -> FileResponse:
    """Download a backup file (a ``pg_dump`` archive, restored with ``folianto restore``)."""
    try:
        path = backups.backup_path(get_settings().backup_dir, name)
    except backups.BackupNotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error
    return FileResponse(path, media_type="application/octet-stream", filename=name)


@router.delete("/backups/{name}", status_code=status.HTTP_204_NO_CONTENT, responses=NOT_FOUND)
async def delete_backup(name: str, _: AdminUser) -> None:
    """Delete a backup file."""
    try:
        backups.delete_backup(get_settings().backup_dir, name)
    except backups.BackupNotFoundError as error:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(error)) from error
