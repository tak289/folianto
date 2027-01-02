"""Database backups: ``pg_dump`` archives in the backup directory.

Everything Folianto knows lives in PostgreSQL (documents in library folders are only read), so
a backup is a dump of the database in ``pg_dump``'s custom format. Backups are made by the job
worker, on request or on the schedule that administrators set in the web interface (stored in
the database, off until switched on), and restored with ``folianto restore``. A dump is written
under a temporary name and renamed when it is complete, so that only finished backups are
listed. The outcome of the last attempt is kept in ``status.json`` next to the backups.
"""

import asyncio
import contextlib
import fcntl
import json
import logging
import os
import re
import tempfile
import time
from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo

from sqlalchemy import Enum
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from folianto.config import Settings
from folianto.models import AppState, Base

log = logging.getLogger(__name__)

Kind = Literal["manual", "scheduled"]
Frequency = Literal["daily", "weekly"]
SCHEDULE_KEY = "backup_schedule"
TIMESTAMP = "%Y%m%dT%H%M%SZ"
NAME = re.compile(r"^folianto-(\d{8}T\d{6}Z)-(manual|scheduled)\.dump$")
PARTIAL = ".partial"
STALE_SECONDS = 3600  # a dump that is being written changes more often than this
STATUS_FILE = "status.json"
# The job queue is not restored: its jobs belong to the moment of the backup.
EXCLUDED_TABLE_DATA = "procrastinate_*"
EMBEDDINGS_TABLE = "page_embeddings"  # created by folianto.semantic, not by a migration
MAX_ERROR_CHARS = 4000
COPY_BYTES = 256 * 1024
# Lines of ``pg_restore --list``: "2; 3079 16389 EXTENSION - vector ".
_ADMIN_ENTRY = re.compile(r"^\d+; \d+ \d+ (COMMENT - )?(EXTENSION|SCHEMA) ")
_VECTOR_ENTRY = re.compile(r"^\d+; \d+ \d+ EXTENSION - vector ", re.MULTILINE)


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
    return directory.is_dir() and any(_in_use(path) for path in directory.glob(f"*{PARTIAL}"))


def _in_use(partial: Path) -> bool:
    """Whether a backup is still being written to this file: its writer holds a lock on it."""
    try:
        with partial.open("rb+") as file:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except (FileNotFoundError, BlockingIOError) as error:
        return isinstance(error, BlockingIOError)
    except OSError:  # no permission, or a file system without locks: go by the last change
        with contextlib.suppress(OSError):
            return time.time() - partial.stat().st_mtime < STALE_SECONDS
        return True
    return False


def remove_stale(directory: Path) -> list[str]:
    """Delete what is left of backups that were interrupted (by a crash or a power failure)."""
    removed = []
    for path in sorted(directory.glob(f"folianto-*{PARTIAL}")) if directory.is_dir() else []:
        if _in_use(path):
            continue
        try:
            path.unlink(missing_ok=True)
        except OSError as error:
            log.warning("cannot delete", extra={"backup": path.name, "error": str(error)})
            continue
        log.info("incomplete backup deleted", extra={"backup": path.name})
        removed.append(path.name)
    return removed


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
    temporary = directory / f".{STATUS_FILE}.{os.getpid()}"
    try:
        temporary.write_text(json.dumps(data, indent=2) + "\n")
        match_owner(temporary, directory)
        temporary.replace(directory / STATUS_FILE)
    except OSError as failure:  # the backup itself is what counts
        log.warning("cannot store the backup status", extra={"error": str(failure)})
        with contextlib.suppress(OSError):
            temporary.unlink(missing_ok=True)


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


async def _start(
    args: list[str],
    env: dict[str, str],
    stdin: int = asyncio.subprocess.DEVNULL,
    stdout: int = asyncio.subprocess.DEVNULL,
) -> asyncio.subprocess.Process:
    try:
        return await asyncio.create_subprocess_exec(
            *args, env=env, stdin=stdin, stdout=stdout, stderr=asyncio.subprocess.PIPE
        )
    except OSError as error:
        raise BackupError(f"cannot run {args[0]}: {error.strerror or error}") from error


def _message(program: str, returncode: int | None, stderr: bytes) -> str:
    text = stderr.decode(errors="replace").strip()
    return text[-MAX_ERROR_CHARS:] or f"{program} exited with {returncode}"


async def run(args: list[str], env: dict[str, str], *, all_errors: bool = False) -> str:
    """Run a PostgreSQL client program and return its output.

    Raises :class:`BackupError` if it fails, with its last message or all of them.
    """
    process = await _start(args, env, stdout=asyncio.subprocess.PIPE)
    try:
        stdout, stderr = await process.communicate()
    except asyncio.CancelledError:  # the worker is stopping
        with contextlib.suppress(ProcessLookupError):
            process.kill()
        await process.communicate()  # wait() can block while there is unread output
        raise
    if process.returncode != 0:
        message = _message(args[0], process.returncode, stderr)
        raise BackupError(message if all_errors else message.splitlines()[-1])
    return stdout.decode(errors="replace")


async def create_backup(settings: Settings, kind: Kind, now: datetime | None = None) -> Backup:
    """Dump the database into a new backup file and record the outcome."""
    now = now or datetime.now(UTC)
    directory = settings.backup_dir
    try:
        directory.mkdir(mode=0o750, parents=True, exist_ok=True)
    except OSError as error:
        raise BackupError(f"cannot create the backup directory {directory}: {error}") from error
    remove_stale(directory)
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
        with _locked_file(partial, directory):
            await run(args, env)
            partial.rename(target)
    except (BackupError, OSError) as error:
        _write_status(directory, now, str(error))
        log.error("backup failed", extra={"backup": target.name, "error": str(error)})
        raise BackupError(str(error)) from error
    _write_status(directory, now, None)
    backup = Backup(
        target.name, target.stat().st_size, now.astimezone(UTC).replace(microsecond=0), kind
    )
    log.info("backup created", extra={"backup": backup.name, "bytes": backup.size})
    return backup


@contextlib.contextmanager
def _locked_file(path: Path, directory: Path) -> Iterator[None]:
    """Create ``path`` for a dump, readable only by its owner from the start (it will hold
    password hashes and tokens), and lock it as long as it is written. Gone if that fails."""
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_RDWR, 0o600), "rb") as file:
        try:
            with contextlib.suppress(OSError):  # not every file system has locks
                fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            match_owner(path, directory)
            yield
        finally:
            path.unlink(missing_ok=True)  # after a success it has its final name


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


def clear_database_sql() -> str:
    """SQL that drops everything Folianto created in the database, and nothing else.

    ``pg_restore --clean`` only drops what the backup contains. Tables added since then (by a
    newer version, or by switching on semantic search) would depend on those and stop it.
    """
    tables = [*Base.metadata.tables, EMBEDDINGS_TABLE, "alembic_version"]
    types = sorted(
        {
            str(column.type.name)
            for table in Base.metadata.tables.values()
            for column in table.columns
            if isinstance(column.type, Enum)
        }
    )
    return f"""
DO $folianto$
DECLARE item record;
BEGIN
    FOR item IN
        SELECT c.oid::regclass AS name FROM pg_class c
        WHERE c.relnamespace = current_schema()::regnamespace AND c.relkind IN ('r', 'p')
          AND (c.relname IN ({_sql_list(tables)}) OR c.relname LIKE 'procrastinate\\_%')
    LOOP
        EXECUTE format('DROP TABLE IF EXISTS %s CASCADE', item.name);
    END LOOP;
    FOR item IN
        SELECT p.oid::regprocedure AS name FROM pg_proc p
        WHERE p.pronamespace = current_schema()::regnamespace
          AND p.proname LIKE 'procrastinate\\_%'
    LOOP
        EXECUTE format('DROP FUNCTION IF EXISTS %s CASCADE', item.name);
    END LOOP;
    FOR item IN
        SELECT t.oid::regtype AS name FROM pg_type t
        WHERE t.typnamespace = current_schema()::regnamespace AND t.typtype IN ('e', 'c')
          AND (t.typname IN ({_sql_list(types)}) OR t.typname LIKE 'procrastinate\\_%')
    LOOP
        EXECUTE format('DROP TYPE IF EXISTS %s', item.name);
    END LOOP;
END
$folianto$;
"""  # noqa: S608 - only names from our own models


def _sql_list(names: Iterable[str]) -> str:
    return ", ".join(f"'{name}'" for name in names)


def restore_list(contents: str) -> tuple[str, bool]:
    """The entries of a backup (``pg_restore --list``) to restore, and whether it needs pgvector.

    The extension and the schema usually belong to the database administrator, so Folianto's
    user can neither drop nor create them. They are left as they are.
    """
    kept = [line for line in contents.splitlines() if not _ADMIN_ENTRY.match(line)]
    return "\n".join(kept) + "\n", bool(_VECTOR_ENTRY.search(contents))


async def restore_backup(settings: Settings, path: Path) -> None:
    """Replace the database contents with the backup in ``path``.

    Folianto's tables are dropped and the backup is restored in a single transaction, so a
    failed restore leaves the database as it was. Stop the server and the worker first.
    """
    dsn, env = connection(settings)
    contents = await run([settings.pg_restore, "--list", str(path)], env, all_errors=True)
    entries, needs_vector = restore_list(contents)
    start = "SET client_min_messages = warning;\nBEGIN;\n" + clear_database_sql()
    if needs_vector:
        start += "CREATE EXTENSION IF NOT EXISTS vector;\n"
    with tempfile.NamedTemporaryFile("w", suffix=".list", encoding="utf-8") as selection:
        selection.write(entries)
        selection.flush()
        dump = [
            settings.pg_restore,
            "--clean",
            "--if-exists",
            "--no-owner",
            "--no-privileges",
            f"--use-list={selection.name}",
            "--file=-",
            str(path),
        ]
        # psql is installed together with pg_restore.
        psql = [
            str(Path(settings.pg_restore).with_name("psql")),
            "--no-psqlrc",
            "--quiet",
            "--set=ON_ERROR_STOP=1",
            f"--dbname={dsn}",
        ]
        await _pipe(dump, psql, env, start, "COMMIT;\n")
    log.info("backup restored", extra={"backup": str(path)})


async def _pipe(
    source: list[str], target: list[str], env: dict[str, str], start: str, end: str
) -> None:
    """Send ``start``, the output of ``source`` and ``end`` to ``target``.

    ``end`` is only sent if ``source`` succeeded: without the COMMIT in it, the database discards
    an incomplete restore.
    """
    writer = await _start(target, env, stdin=asyncio.subprocess.PIPE)
    try:
        reader = await _start(source, env, stdout=asyncio.subprocess.PIPE)
    except BackupError:
        writer.kill()
        await writer.wait()
        raise
    assert writer.stdin is not None and reader.stdout is not None  # noqa: S101 - pipes, see above
    assert writer.stderr is not None and reader.stderr is not None  # noqa: S101
    # Read the messages all the time, so that neither program waits for a full pipe.
    reader_errors = asyncio.create_task(reader.stderr.read())
    writer_errors = asyncio.create_task(writer.stderr.read())
    stopped = False
    try:
        writer.stdin.write(start.encode())
        while chunk := await reader.stdout.read(COPY_BYTES):
            writer.stdin.write(chunk)
            await writer.stdin.drain()
    except (BrokenPipeError, ConnectionResetError):  # the target gave up; it says why below
        stopped = True
        with contextlib.suppress(ProcessLookupError):
            reader.kill()
        # In some Python versions (3.12, 3.14.4), wait() blocks as long as there is unread output.
        while await reader.stdout.read(COPY_BYTES):
            pass
    complete = await reader.wait() == 0 and not stopped
    with contextlib.suppress(BrokenPipeError, ConnectionResetError):
        if complete:
            writer.stdin.write(end.encode())
            await writer.stdin.drain()
        writer.stdin.close()
        await writer.stdin.wait_closed()
    await writer.wait()
    if writer.returncode != 0:
        raise BackupError(_message(target[0], writer.returncode, await writer_errors))
    if not complete:
        raise BackupError(_message(source[0], reader.returncode, await reader_errors))
