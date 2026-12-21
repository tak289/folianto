"""Database backups: ``pg_dump`` archives in the backup directory.

Everything Folianto knows lives in PostgreSQL (documents in library folders are only read), so
a backup is a dump of the database in ``pg_dump``'s custom format. Backups are made by the job
worker, on request or on the schedule that administrators set in the web interface (stored in
the database, off until switched on), and restored with ``folianto restore``. A dump is written
under a temporary name and renamed when it is complete, so that only finished backups are
listed. The outcome of the last attempt is kept in ``status.json`` next to the backups.
"""

import asyncio
import json
import logging
import os
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from folianto.config import Settings
from folianto.models import AppState

log = logging.getLogger(__name__)

Kind = Literal["manual", "scheduled"]
Frequency = Literal["daily", "weekly"]
SCHEDULE_KEY = "backup_schedule"
TIMESTAMP = "%Y%m%dT%H%M%SZ"
NAME = re.compile(r"^folianto-(\d{8}T\d{6}Z)-(manual|scheduled)\.dump$")
PARTIAL = ".partial"
STATUS_FILE = "status.json"
# The job queue is not restored: its jobs belong to the moment of the backup.
EXCLUDED_TABLE_DATA = "procrastinate_*"


class BackupError(Exception):
    """A backup or restore failed."""


class BackupNotFoundError(BackupError):
    """No backup with this name."""


@dataclass(frozen=True)
class Backup:
    name: str
    size: int
    created: datetime
    kind: Kind


@dataclass(frozen=True)
class BackupStatus:
    last_attempt: datetime | None = None
    last_success: datetime | None = None
    last_error: str | None = None


@dataclass(frozen=True)
class Schedule:
    """When the worker makes backups by itself. Off by default."""

    enabled: bool = False
    frequency: Frequency = "daily"
    time: str = "02:30"  # local time in ``timezone``, HH:MM
    weekday: int = 6  # for weekly backups: 0 is Monday, 6 is Sunday
    timezone: str = "UTC"
    keep: int = 7  # scheduled backups to keep; manual ones are never deleted automatically


async def get_schedule(db: AsyncSession) -> Schedule:
    """The backup schedule set by an administrator (the default before one is saved)."""
    state = await db.get(AppState, SCHEDULE_KEY)
    if state is None:
        return Schedule()
    try:
        return Schedule(**json.loads(state.value))
    except (ValueError, TypeError):
        log.warning("invalid backup schedule in the database, using the default")
        return Schedule()


async def save_schedule(db: AsyncSession, schedule: Schedule) -> None:
    """Store the backup schedule; the worker uses it from its next check on."""
    value = json.dumps(asdict(schedule))
    state = await db.get(AppState, SCHEDULE_KEY)
    if state is None:
        db.add(AppState(key=SCHEDULE_KEY, value=value))
    else:
        state.value = value
    await db.flush()
    log.info("backup schedule saved", extra=asdict(schedule))


def last_slot(schedule: Schedule, now: datetime) -> datetime:
    """The most recent planned backup time at or before ``now``."""
    local = now.astimezone(ZoneInfo(schedule.timezone))
    hour, minute = (int(part) for part in schedule.time.split(":"))
    slot = local.replace(hour=hour, minute=minute, second=0, microsecond=0)
    if schedule.frequency == "weekly":
        slot -= timedelta(days=(local.weekday() - schedule.weekday) % 7)
        period = timedelta(days=7)
    else:
        period = timedelta(days=1)
    if slot > local:
        slot -= period
    return slot.astimezone(UTC)


def due(schedule: Schedule, now: datetime, directory: Path) -> bool:
    """Whether a scheduled backup is due: switched on, none since the last planned time, and
    no failed attempt since then either (a failure is retried at the next planned time)."""
    if not schedule.enabled:
        return False
    slot = last_slot(schedule, now)
    scheduled = [b for b in list_backups(directory) if b.kind == "scheduled"]
    if scheduled and scheduled[0].created >= slot:
        return False
    status = read_status(directory)
    if status.last_error is None or status.last_attempt is None:
        return True
    return status.last_attempt < slot


def backup_name(kind: Kind, now: datetime) -> str:
    """File name of a backup made at ``now``."""
    return f"folianto-{now.astimezone(UTC).strftime(TIMESTAMP)}-{kind}.dump"


def parse(path: Path) -> Backup | None:
    """The backup in ``path``, or None if it is not a finished backup file."""
    match = NAME.match(path.name)
    if match is None or not path.is_file():
        return None
    created = datetime.strptime(match[1], TIMESTAMP).replace(tzinfo=UTC)
    kind: Kind = "manual" if match[2] == "manual" else "scheduled"
    return Backup(path.name, path.stat().st_size, created, kind)


def list_backups(directory: Path) -> list[Backup]:
    """All finished backups in ``directory``, newest first."""
    if not directory.is_dir():
        return []
    found = (parse(path) for path in directory.iterdir())
    return sorted((b for b in found if b is not None), key=lambda b: b.created, reverse=True)


def in_progress(directory: Path) -> bool:
    """Whether a backup is being written right now."""
    return directory.is_dir() and any(directory.glob(f"*{PARTIAL}"))


def backup_path(directory: Path, name: str) -> Path:
    """The file of the backup ``name``; only names of backups are accepted, never paths."""
    path = directory / name
    if NAME.match(name) is None or not path.is_file():
        raise BackupNotFoundError(f"no backup named {name!r}")
    return path


def read_status(directory: Path) -> BackupStatus:
    """The outcome of the last backup attempt (empty before the first one)."""
    try:
        data = json.loads((directory / STATUS_FILE).read_text())
        return BackupStatus(
            last_attempt=_time(data.get("last_attempt")),
            last_success=_time(data.get("last_success")),
            last_error=data.get("last_error"),
        )
    except (OSError, ValueError, AttributeError):
        return BackupStatus()


def _time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _write_status(directory: Path, now: datetime, error: str | None) -> None:
    previous = read_status(directory)
    last_success = previous.last_success if error else now
    data = {
        "last_attempt": now.isoformat(),
        "last_success": last_success.isoformat() if last_success else None,
        "last_error": error,
    }
    (directory / STATUS_FILE).write_text(json.dumps(data, indent=2) + "\n")


def connection(settings: Settings) -> tuple[str, dict[str, str]]:
    """The libpq connection string without the password, and the environment that carries it.

    The password goes into ``PGPASSWORD`` so that it does not show up in the process list.
    """
    url = make_url(settings.database_url)
    env = dict(os.environ)
    if url.password is not None:
        env["PGPASSWORD"] = str(url.password)
    dsn = url._replace(drivername="postgresql", password=None).render_as_string(hide_password=False)
    return dsn, env


async def run(args: list[str], env: dict[str, str]) -> None:
    """Run a PostgreSQL client program; raise :class:`BackupError` if it fails."""
    try:
        process = await asyncio.create_subprocess_exec(
            *args,
            env=env,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
        )
    except OSError as error:
        raise BackupError(f"cannot run {args[0]}: {error.strerror or error}") from error
    _, stderr = await process.communicate()
    if process.returncode != 0:
        message = stderr.decode(errors="replace").strip().splitlines()
        raise BackupError(message[-1] if message else f"{args[0]} exited with {process.returncode}")


async def create_backup(settings: Settings, kind: Kind, now: datetime | None = None) -> Backup:
    """Dump the database into a new backup file and record the outcome."""
    now = now or datetime.now(UTC)
    directory = settings.backup_dir
    try:
        directory.mkdir(mode=0o750, parents=True, exist_ok=True)
    except OSError as error:
        raise BackupError(f"cannot create the backup directory {directory}: {error}") from error
    target = directory / backup_name(kind, now)
    partial = target.with_name(target.name + PARTIAL)
    dsn, env = connection(settings)
    args = [
        settings.pg_dump,
        "--format=custom",
        f"--exclude-table-data={EXCLUDED_TABLE_DATA}",
        f"--file={partial}",
        f"--dbname={dsn}",
    ]
    try:
        await run(args, env)
        partial.chmod(0o600)  # the dump holds password hashes and tokens
        match_owner(partial, directory)
        partial.rename(target)
    except (BackupError, OSError) as error:
        partial.unlink(missing_ok=True)
        _write_status(directory, now, str(error))
        log.error("backup failed", extra={"backup": target.name, "error": str(error)})
        raise BackupError(str(error)) from error
    _write_status(directory, now, None)
    backup = Backup(
        target.name, target.stat().st_size, now.astimezone(UTC).replace(microsecond=0), kind
    )
    log.info("backup created", extra={"backup": backup.name, "bytes": backup.size})
    return backup


def match_owner(path: Path, directory: Path) -> None:
    """Run as root (``sudo folianto backup``), give the file to the owner of the directory, so
    that the service can list, download and delete it like its own backups."""
    if os.geteuid() == 0:
        owner = directory.stat()
        os.chown(path, owner.st_uid, owner.st_gid)


def prune(directory: Path, keep: int) -> list[str]:
    """Delete all but the ``keep`` newest scheduled backups. Manual backups are kept."""
    scheduled = [b for b in list_backups(directory) if b.kind == "scheduled"]
    removed = [b.name for b in scheduled[max(keep, 0) :]]
    for name in removed:
        (directory / name).unlink(missing_ok=True)
        log.info("old backup deleted", extra={"backup": name})
    return removed


def delete_backup(directory: Path, name: str) -> None:
    """Delete one backup."""
    backup_path(directory, name).unlink()
    log.info("backup deleted", extra={"backup": name})


async def restore_backup(settings: Settings, path: Path) -> None:
    """Replace the database contents with the backup in ``path``.

    Objects in the backup are dropped and recreated in a single transaction, so a failed
    restore leaves the database as it was. Stop the server and the worker first.
    """
    dsn, env = connection(settings)
    args = [
        settings.pg_restore,
        "--clean",
        "--if-exists",
        "--no-owner",
        "--no-privileges",
        "--single-transaction",
        "--exit-on-error",
        f"--dbname={dsn}",
        str(path),
    ]
    await run(args, env)
    log.info("backup restored", extra={"backup": str(path)})
