import asyncio
import contextlib
import fcntl
import json
import logging
import os
import re
import shutil
import stat
import subprocess
import sys
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from sqlalchemy import make_url, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from folianto import backups
from folianto.cli import alembic_config
from folianto.config import Settings
from folianto.models import AppState, Group

NOW = datetime(2027, 3, 4, 5, 6, 7, 890, tzinfo=UTC)


def fake_program(tmp_path: Path, name: str, body: str) -> str:
    """A stand-in for pg_dump or pg_restore: a Python script that records its arguments."""
    script = tmp_path / name
    script.write_text(
        f"#!{sys.executable}\n"
        "import json, os, sys\n"
        f"open({str(tmp_path / (name + '.args'))!r}, 'w').write(json.dumps(\n"
        "    {'args': sys.argv[1:], 'password': os.environ.get('PGPASSWORD')}))\n" + body
    )
    script.chmod(0o755)
    return str(script)


def recorded(tmp_path: Path, name: str) -> dict[str, object]:
    result: dict[str, object] = json.loads((tmp_path / f"{name}.args").read_text())
    return result


DUMP_OK = (
    "target = next(a for a in sys.argv if a.startswith('--file='))[7:]\n"
    "open(target, 'wb').write(b'PGDMP')\n"
)
FAIL = "sys.stderr.write('pg_dump: warning\\npg_dump: error: connection refused\\n')\nsys.exit(1)\n"


def make(directory: Path, *names: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for name in names:
        (directory / name).write_bytes(b"x" * 3)


def test_backup_name_is_utc() -> None:
    assert backups.backup_name("manual", NOW) == "folianto-20270304T050607Z-manual.dump"


def test_parse_accepts_only_finished_backups(tmp_path: Path) -> None:
    make(tmp_path, "folianto-20270304T050607Z-scheduled.dump", "notes.txt")
    (tmp_path / "folianto-20270304T050608Z-manual.dump").mkdir()
    backup = backups.parse(tmp_path / "folianto-20270304T050607Z-scheduled.dump")
    assert backup == backups.Backup(
        "folianto-20270304T050607Z-scheduled.dump", 3, NOW.replace(microsecond=0), "scheduled"
    )
    assert backups.parse(tmp_path / "notes.txt") is None
    assert backups.parse(tmp_path / "folianto-20270304T050608Z-manual.dump") is None


def test_list_backups_newest_first(tmp_path: Path) -> None:
    make(
        tmp_path,
        "folianto-20270101T000000Z-manual.dump",
        "folianto-20270301T000000Z-scheduled.dump",
        "folianto-20270201T000000Z-manual.dump.partial",
        "status.json",
    )
    names = [b.name for b in backups.list_backups(tmp_path)]
    assert names == [
        "folianto-20270301T000000Z-scheduled.dump",
        "folianto-20270101T000000Z-manual.dump",
    ]
    assert backups.list_backups(tmp_path / "missing") == []


def test_in_progress(tmp_path: Path) -> None:
    assert not backups.in_progress(tmp_path / "missing")
    make(tmp_path, "folianto-20270101T000000Z-manual.dump")
    assert not backups.in_progress(tmp_path)
    make(tmp_path, PARTIAL)
    assert not backups.in_progress(tmp_path)  # left over: nobody is writing it
    with writing(tmp_path / PARTIAL):
        assert backups.in_progress(tmp_path)


PARTIAL = "folianto-20270201T000000Z-manual.dump.partial"


@contextlib.contextmanager
def writing(path: Path) -> Iterator[None]:
    """Hold the lock of a backup that is being written."""
    with path.open("rb+") as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        yield


def test_remove_stale(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    assert backups.remove_stale(tmp_path / "missing") == []
    other = "other.partial"
    make(tmp_path, PARTIAL, other, "folianto-20270101T000000Z-manual.dump")
    with writing(tmp_path / PARTIAL):
        assert backups.remove_stale(tmp_path) == []
    assert backups.remove_stale(tmp_path) == [PARTIAL]
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "folianto-20270101T000000Z-manual.dump",
        other,
    ]


def test_remove_stale_without_locks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def no_locks(file: object, operation: int) -> None:
        raise OSError("not supported")

    monkeypatch.setattr("fcntl.flock", no_locks)
    make(tmp_path, PARTIAL)
    assert backups.in_progress(tmp_path)
    assert backups.remove_stale(tmp_path) == []
    os.utime(tmp_path / PARTIAL, (0, 0))
    with monkeypatch.context() as patch:
        patch.setattr(Path, "unlink", lambda self, missing_ok=False: no_locks(self, 0))
        assert backups.remove_stale(tmp_path) == []
    assert "cannot delete" in caplog.text
    assert backups.remove_stale(tmp_path) == [PARTIAL]


async def test_dump_is_private_and_locked_while_it_is_written(tmp_path: Path) -> None:
    check = (
        "import fcntl, stat\n"
        "target = next(a for a in sys.argv if a.startswith('--file='))[7:]\n"
        "with open(target, 'wb') as file:\n"
        "    print(oct(stat.S_IMODE(os.stat(target).st_mode)), file=sys.stderr)\n"
        "    try:\n"
        "        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)\n"
        "    except BlockingIOError:\n"
        "        sys.exit('mode ' + oct(stat.S_IMODE(os.stat(target).st_mode)) + ', locked')\n"
    )
    settings = Settings(backup_dir=tmp_path, pg_dump=fake_program(tmp_path, "pg_dump", check))
    with pytest.raises(backups.BackupError, match=r"^mode 0o600, locked$"):
        await backups.create_backup(settings, "manual")


async def test_stopping_the_worker_stops_the_dump(tmp_path: Path) -> None:
    slow = "import time\ntime.sleep(60)\n"
    settings = Settings(backup_dir=tmp_path, pg_dump=fake_program(tmp_path, "pg_dump", slow))
    task = asyncio.create_task(backups.create_backup(settings, "manual"))
    await asyncio.sleep(0.2)
    assert backups.in_progress(tmp_path)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert not [name for name in os.listdir(tmp_path) if name.endswith(".partial")]


async def test_backup_succeeds_without_its_status(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "status.json").mkdir()  # cannot be replaced by a file
    settings = Settings(backup_dir=tmp_path, pg_dump=fake_program(tmp_path, "pg_dump", DUMP_OK))
    backup = await backups.create_backup(settings, "manual")
    assert backups.list_backups(tmp_path) == [backup]
    assert "cannot store the backup status" in caplog.text
    assert not [name for name in os.listdir(tmp_path) if name.startswith(".status")]


@pytest.mark.parametrize(
    "name",
    [
        "folianto-20270101T000000Z-manual.dump.partial",
        "../folianto-20270101T000000Z-manual.dump",
        "folianto-20270102T000000Z-manual.dump",  # does not exist
        "status.json",
    ],
)
def test_backup_path_rejects_other_files(tmp_path: Path, name: str) -> None:
    make(tmp_path / "b", "folianto-20270101T000000Z-manual.dump", "status.json")
    make(tmp_path, "folianto-20270101T000000Z-manual.dump")
    with pytest.raises(backups.BackupNotFoundError):
        backups.backup_path(tmp_path / "b", name)


def test_backup_path(tmp_path: Path) -> None:
    make(tmp_path, "folianto-20270101T000000Z-manual.dump")
    path = backups.backup_path(tmp_path, "folianto-20270101T000000Z-manual.dump")
    assert path == tmp_path / "folianto-20270101T000000Z-manual.dump"


def test_read_status_without_or_with_a_broken_file(tmp_path: Path) -> None:
    assert backups.read_status(tmp_path) == backups.BackupStatus()
    (tmp_path / "status.json").write_text("[1]")
    assert backups.read_status(tmp_path) == backups.BackupStatus()
    (tmp_path / "status.json").write_text("{")
    assert backups.read_status(tmp_path) == backups.BackupStatus()


def test_connection_moves_the_password_into_the_environment() -> None:
    settings = Settings(database_url="postgresql+psycopg://user:s%40cret@db:5433/lib")
    dsn, env = backups.connection(settings)
    assert dsn == "postgresql://user@db:5433/lib"
    assert env["PGPASSWORD"] == "s@cret"


def test_connection_without_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PGPASSWORD", raising=False)
    dsn, env = backups.connection(Settings(database_url="postgresql+psycopg://user@/lib"))
    assert dsn == "postgresql://user@/lib"
    assert "PGPASSWORD" not in env


async def test_run_reports_the_last_error_line(tmp_path: Path) -> None:
    program = fake_program(tmp_path, "pg_dump", FAIL)
    with pytest.raises(backups.BackupError, match=r"^pg_dump: error: connection refused$"):
        await backups.run([program], {})


async def test_run_reports_the_exit_code_without_output(tmp_path: Path) -> None:
    program = fake_program(tmp_path, "pg_dump", "sys.exit(3)\n")
    with pytest.raises(backups.BackupError, match="exited with 3"):
        await backups.run([program], {})


async def test_run_reports_a_missing_program(tmp_path: Path) -> None:
    with pytest.raises(backups.BackupError, match="cannot run"):
        await backups.run([str(tmp_path / "missing")], {})


async def test_create_backup(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="folianto.backups")
    settings = Settings(
        database_url="postgresql+psycopg://u:pw@db/lib",
        backup_dir=tmp_path / "backups",
        pg_dump=fake_program(tmp_path, "pg_dump", DUMP_OK),
    )
    backup = await backups.create_backup(settings, "scheduled", now=NOW)
    assert backup == backups.Backup(
        "folianto-20270304T050607Z-scheduled.dump", 5, NOW.replace(microsecond=0), "scheduled"
    )
    path = tmp_path / "backups" / backup.name
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert stat.S_IMODE((tmp_path / "backups").stat().st_mode) == 0o750
    call = recorded(tmp_path, "pg_dump")
    assert call["password"] == "pw"
    assert call["args"] == [
        "--format=custom",
        "--exclude-table-data=procrastinate_*",
        f"--file={path}.partial",
        "--dbname=postgresql://u@db/lib",
    ]
    assert backups.read_status(settings.backup_dir) == backups.BackupStatus(NOW, NOW, None)
    assert "backup created" in caplog.text


async def test_failed_backup_leaves_no_file_and_records_the_error(tmp_path: Path) -> None:
    good = Settings(backup_dir=tmp_path, pg_dump=fake_program(tmp_path, "good", DUMP_OK))
    await backups.create_backup(good, "manual", now=NOW)
    bad = Settings(backup_dir=tmp_path, pg_dump=fake_program(tmp_path, "pg_dump", FAIL))
    later = NOW.replace(hour=6)
    with pytest.raises(backups.BackupError, match="connection refused"):
        await backups.create_backup(bad, "manual", now=later)
    assert [b.created for b in backups.list_backups(tmp_path)] == [NOW.replace(microsecond=0)]
    assert not backups.in_progress(tmp_path)
    status = backups.read_status(tmp_path)
    assert status.last_attempt == later
    assert status.last_success == NOW
    assert status.last_error == "pg_dump: error: connection refused"


async def test_failed_backup_without_any_earlier_success(tmp_path: Path) -> None:
    bad = Settings(backup_dir=tmp_path, pg_dump=fake_program(tmp_path, "pg_dump", FAIL))
    with pytest.raises(backups.BackupError):
        await backups.create_backup(bad, "manual", now=NOW)
    assert backups.read_status(tmp_path).last_success is None


async def test_create_backup_reports_an_unusable_directory(tmp_path: Path) -> None:
    (tmp_path / "file").write_text("")
    settings = Settings(backup_dir=tmp_path / "file" / "backups")
    with pytest.raises(backups.BackupError, match="cannot create the backup directory"):
        await backups.create_backup(settings, "manual")


@pytest.mark.parametrize(("euid", "changed"), [(0, True), (1000, False)])
def test_match_owner_as_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, euid: int, changed: bool
) -> None:
    calls: list[tuple[Path, int, int]] = []
    monkeypatch.setattr("os.geteuid", lambda: euid)
    monkeypatch.setattr("os.chown", lambda path, uid, gid: calls.append((path, uid, gid)))
    backups.match_owner(tmp_path / "file", tmp_path)
    owner = tmp_path.stat()
    assert calls == ([(tmp_path / "file", owner.st_uid, owner.st_gid)] if changed else [])


def test_prune_keeps_manual_and_the_newest_scheduled_backups(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.INFO, logger="folianto.backups")
    make(
        tmp_path,
        "folianto-20270101T000000Z-manual.dump",
        "folianto-20270102T000000Z-scheduled.dump",
        "folianto-20270103T000000Z-scheduled.dump",
        "folianto-20270104T000000Z-scheduled.dump",
    )
    assert backups.prune(tmp_path, 2) == ["folianto-20270102T000000Z-scheduled.dump"]
    assert len(backups.list_backups(tmp_path)) == 3
    assert backups.prune(tmp_path, -1) == [
        "folianto-20270104T000000Z-scheduled.dump",
        "folianto-20270103T000000Z-scheduled.dump",
    ]
    assert [b.kind for b in backups.list_backups(tmp_path)] == ["manual"]
    assert "old backup deleted" in caplog.text


def test_delete_backup(tmp_path: Path) -> None:
    make(tmp_path, "folianto-20270101T000000Z-manual.dump")
    backups.delete_backup(tmp_path, "folianto-20270101T000000Z-manual.dump")
    assert backups.list_backups(tmp_path) == []
    with pytest.raises(backups.BackupNotFoundError):
        backups.delete_backup(tmp_path, "folianto-20270101T000000Z-manual.dump")


CONTENTS = """;
; Archive created at 2027-01-01 02:30:00 UTC
;
5; 2615 2200 SCHEMA - public folianto
2; 3079 16389 EXTENSION - vector 
3801; 0 0 COMMENT - EXTENSION vector 
220; 1259 16725 TABLE public groups folianto
"""  # noqa: W291 - as pg_restore prints it
RESTORE_OK = (
    "if '--list' in sys.argv:\n"
    f"    sys.stdout.write({CONTENTS!r})\n"
    "else:\n"
    "    listed = next(a for a in sys.argv if a.startswith('--use-list='))[11:]\n"
    "    sys.stdout.write('-- ' + open(listed).read().replace('\\n', '|') + '\\n')\n"
)
PSQL_OK = "open(sys.argv[0] + '.sql', 'w').write(sys.stdin.read())\n"


def restore_settings(tmp_path: Path, pg_restore: str, psql: str) -> Settings:
    fake_program(tmp_path, "psql", psql)
    return Settings(
        database_url="postgresql+psycopg://u:pw@db/lib",
        pg_restore=fake_program(tmp_path, "pg_restore", pg_restore),
    )


async def test_restore_backup(tmp_path: Path) -> None:
    await backups.restore_backup(
        restore_settings(tmp_path, RESTORE_OK, PSQL_OK), tmp_path / "x.dump"
    )
    psql = recorded(tmp_path, "psql")
    assert psql["password"] == "pw"
    assert psql["args"] == [
        "--no-psqlrc",
        "--quiet",
        "--set=ON_ERROR_STOP=1",
        "--dbname=postgresql://u@db/lib",
    ]
    sql = (tmp_path / "psql.sql").read_text()
    assert sql.index("BEGIN;") < sql.index("DROP TABLE") < sql.index("CREATE EXTENSION IF NOT")
    assert sql.endswith("COMMIT;\n")
    assert "TABLE public groups" in sql
    assert "EXTENSION - vector" not in sql
    assert "SCHEMA - public" not in sql


def test_restore_list_without_pgvector() -> None:
    entries = "220; 1259 16725 TABLE public groups folianto\n"
    assert backups.restore_list(entries) == (entries, False)


async def test_incomplete_restore_is_not_committed(tmp_path: Path) -> None:
    broken = RESTORE_OK + "    sys.stderr.write('one\\ntwo\\n')\n    sys.exit(1)\n"
    with pytest.raises(backups.BackupError, match=r"^one\ntwo$"):
        await backups.restore_backup(
            restore_settings(tmp_path, broken, PSQL_OK), tmp_path / "x.dump"
        )
    assert "COMMIT" not in (tmp_path / "psql.sql").read_text()


async def test_restore_reports_all_messages_of_psql(tmp_path: Path) -> None:
    endless = RESTORE_OK + "    while True: sys.stdout.write('-- data\\n' * 10000)\n"
    failing = "sys.stderr.write('ERROR: cause\\nDETAIL: more\\n')\nsys.exit(3)\n"
    with pytest.raises(backups.BackupError, match=r"^ERROR: cause\nDETAIL: more$"):
        await backups.restore_backup(
            restore_settings(tmp_path, endless, failing), tmp_path / "x.dump"
        )


async def test_restore_with_missing_programs(tmp_path: Path) -> None:
    settings = restore_settings(tmp_path, RESTORE_OK, PSQL_OK)
    (tmp_path / "psql").unlink()
    with pytest.raises(backups.BackupError, match=r"cannot run .*psql"):
        await backups.restore_backup(settings, tmp_path / "x.dump")
    with pytest.raises(backups.BackupError, match="cannot run nothing"):
        await backups._pipe(["nothing"], ["cat"], dict(os.environ), "", "")


def client_major_version(program: str) -> int | None:
    path = shutil.which(program)
    if path is None:
        return None
    output = subprocess.run([path, "--version"], capture_output=True, text=True, check=True)  # noqa: S603
    match = re.search(r"(\d+)(?:\.\d+)?", output.stdout)
    return int(match[1]) if match else None


async def require_client_programs(db: AsyncSession) -> None:
    server = int(str(await db.scalar(text("SHOW server_version_num")))) // 10000
    client = client_major_version("pg_dump")
    if client is None or client < server or client_major_version("pg_restore") is None:
        pytest.skip(f"needs pg_dump and pg_restore of PostgreSQL {server} or newer")


async def group_names(db: AsyncSession) -> list[str]:
    db.expire_all()
    names = list((await db.scalars(select(Group.name))).all())
    await db.rollback()  # do not hold locks
    return names


async def test_backup_and_restore_round_trip(
    db: AsyncSession, database_url: str, tmp_path: Path
) -> None:
    """With the real PostgreSQL client programs against the test database."""
    await require_client_programs(db)
    db.add(Group(name="before", description=""))
    await db.commit()
    settings = Settings(database_url=database_url, backup_dir=tmp_path)
    backup = await backups.create_backup(settings, "manual")
    await db.execute(text("DELETE FROM groups"))
    db.add(Group(name="after", description=""))
    await db.commit()

    await backups.restore_backup(settings, tmp_path / backup.name)
    assert await group_names(db) == ["before"]


@pytest.fixture
async def scratch_settings(
    db: AsyncSession, database_url: str, tmp_path: Path
) -> AsyncIterator[Settings]:
    """A separate empty database, for tests that change the schema."""
    await require_client_programs(db)
    url = make_url(database_url)
    name = f"{url.database}_restore"
    engine = create_async_engine(database_url, isolation_level="AUTOCOMMIT")
    async with engine.connect() as connection:
        await connection.execute(text(f'DROP DATABASE IF EXISTS "{name}"'))
        await connection.execute(text(f'CREATE DATABASE "{name}"'))
    yield Settings(
        database_url=url.set(database=name).render_as_string(hide_password=False),
        backup_dir=tmp_path,
    )
    async with engine.connect() as connection:
        await connection.execute(text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    await engine.dispose()


async def execute(settings: Settings, *statements: str) -> list[object]:
    """Run SQL in its own connection; returns the first column of the last result."""
    engine = create_async_engine(settings.database_url)
    try:
        async with engine.begin() as connection:
            for statement in statements:
                result = await connection.execute(text(statement))
            return list(result.scalars()) if result.returns_rows else []
    finally:
        await engine.dispose()


async def migrate(settings: Settings, revision: str) -> None:
    await asyncio.to_thread(command.upgrade, alembic_config(settings), revision)


async def test_restore_a_backup_of_an_older_version(scratch_settings: Settings) -> None:
    """Tables that the backup does not know depend on tables it replaces."""
    settings = scratch_settings
    await migrate(settings, "0004")
    await execute(
        settings,
        "INSERT INTO groups (name, description) VALUES ('before', '')",
        "CREATE TABLE of_another_program (id integer)",
    )
    backup = await backups.create_backup(settings, "manual")
    await migrate(settings, "head")
    await execute(settings, "DELETE FROM groups")

    await backups.restore_backup(settings, settings.backup_dir / backup.name)
    assert await execute(settings, "SELECT name FROM groups") == ["before"]
    assert await execute(settings, "SELECT to_regclass('thumbnails') IS NULL") == [True]
    await migrate(settings, "head")
    assert await execute(settings, "SELECT to_regclass('thumbnails') IS NULL") == [False]


async def test_restore_keeps_tables_of_other_programs(scratch_settings: Settings) -> None:
    settings = scratch_settings
    await migrate(settings, "head")
    backup = await backups.create_backup(settings, "manual")
    await execute(
        settings,
        "CREATE TABLE of_another_program (id integer)",
        "INSERT INTO of_another_program VALUES (7)",
    )
    await backups.restore_backup(settings, settings.backup_dir / backup.name)
    assert await execute(settings, "SELECT id FROM of_another_program") == [7]


EMBEDDINGS = (
    "CREATE TABLE page_embeddings (document_id integer NOT NULL, number integer NOT NULL, "
    "embedding vector(3), FOREIGN KEY (document_id, number) "
    "REFERENCES pages (document_id, number) ON DELETE CASCADE)"
)


async def test_restore_with_semantic_search(scratch_settings: Settings) -> None:
    """Switched on after the backup, then part of the backup, then into an empty database."""
    settings = scratch_settings
    try:
        await execute(settings, "CREATE EXTENSION vector")
    except DBAPIError:
        pytest.skip("needs the pgvector extension")
    await migrate(settings, "head")
    without = await backups.create_backup(settings, "manual", datetime(2027, 1, 1, tzinfo=UTC))
    await execute(settings, EMBEDDINGS)
    with_embeddings = await backups.create_backup(
        settings, "manual", datetime(2027, 1, 2, tzinfo=UTC)
    )
    exists = "SELECT to_regclass('page_embeddings') IS NOT NULL"

    await backups.restore_backup(settings, settings.backup_dir / without.name)
    assert await execute(settings, exists) == [False]
    await backups.restore_backup(settings, settings.backup_dir / with_embeddings.name)
    assert await execute(settings, exists) == [True]
    await execute(settings, "DROP SCHEMA public CASCADE", "CREATE SCHEMA public")
    await backups.restore_backup(settings, settings.backup_dir / with_embeddings.name)
    assert await execute(settings, exists) == [True]


async def test_failed_restore_leaves_the_database_as_it_was(scratch_settings: Settings) -> None:
    settings = scratch_settings
    await migrate(settings, "head")
    backup = await backups.create_backup(settings, "manual")
    await execute(
        settings,
        "INSERT INTO groups (name, description) VALUES ('after', '')",
        # The renamed table keeps the name of its index, so recreating "groups" fails.
        "ALTER TABLE groups RENAME TO renamed",
    )
    file = settings.backup_dir / backup.name
    with pytest.raises(backups.BackupError, match="cannot drop sequence"):
        await backups.restore_backup(settings, file)
    assert await execute(settings, "SELECT name FROM renamed") == ["after"]


async def test_schedule_is_off_until_saved(db: AsyncSession) -> None:
    assert await backups.get_schedule(db) == backups.Schedule()
    weekly = backups.Schedule(enabled=True, frequency="weekly", weekday=2, keep=3)
    await backups.save_schedule(db, weekly)
    await backups.save_schedule(db, weekly)  # updates the stored value
    await db.commit()
    assert await backups.get_schedule(db) == weekly


async def test_invalid_stored_schedule_falls_back_to_the_default(db: AsyncSession) -> None:
    db.add(AppState(key=backups.SCHEDULE_KEY, value='{"unknown": 1}'))
    await db.commit()
    assert await backups.get_schedule(db) == backups.Schedule()


@pytest.mark.parametrize(
    ("schedule", "now", "slot"),
    [
        # daily at 02:30 UTC
        (backups.Schedule(), "2027-03-04T05:00:00+00:00", "2027-03-04T02:30:00+00:00"),
        (backups.Schedule(), "2027-03-04T02:29:59+00:00", "2027-03-03T02:30:00+00:00"),
        (backups.Schedule(), "2027-03-04T02:30:00+00:00", "2027-03-04T02:30:00+00:00"),
        # daily at 02:30 in Berlin (UTC+1 in winter, UTC+2 in summer)
        (
            backups.Schedule(timezone="Europe/Berlin"),
            "2027-01-10T12:00:00+00:00",
            "2027-01-10T01:30:00+00:00",
        ),
        (
            backups.Schedule(timezone="Europe/Berlin"),
            "2027-07-10T12:00:00+00:00",
            "2027-07-10T00:30:00+00:00",
        ),
        # weekly on Sunday (2027-03-07 is a Sunday)
        (
            backups.Schedule(frequency="weekly"),
            "2027-03-09T12:00:00+00:00",
            "2027-03-07T02:30:00+00:00",
        ),
        (
            backups.Schedule(frequency="weekly"),
            "2027-03-07T01:00:00+00:00",
            "2027-02-28T02:30:00+00:00",
        ),
    ],
)
def test_last_slot(schedule: backups.Schedule, now: str, slot: str) -> None:
    assert backups.last_slot(schedule, datetime.fromisoformat(now)) == datetime.fromisoformat(slot)


def test_due(tmp_path: Path) -> None:
    on = backups.Schedule(enabled=True)
    now = datetime(2027, 3, 4, 5, tzinfo=UTC)
    assert not backups.due(backups.Schedule(), now, tmp_path)  # off
    assert backups.due(on, now, tmp_path)  # nothing yet
    make(tmp_path, "folianto-20270303T023000Z-scheduled.dump")
    assert backups.due(on, now, tmp_path)  # yesterday's
    make(tmp_path, "folianto-20270304T040000Z-manual.dump")
    assert backups.due(on, now, tmp_path)  # manual backups do not count
    make(tmp_path, "folianto-20270304T023012Z-scheduled.dump")
    assert not backups.due(on, now, tmp_path)  # today's is there


def test_due_does_not_retry_a_failure_before_the_next_slot(tmp_path: Path) -> None:
    on = backups.Schedule(enabled=True)
    now = datetime(2027, 3, 4, 5, tzinfo=UTC)
    (tmp_path / "status.json").write_text(
        '{"last_attempt": "2027-03-04T02:30:05+00:00", "last_error": "disk full"}'
    )
    assert not backups.due(on, now, tmp_path)
    (tmp_path / "status.json").write_text(
        '{"last_attempt": "2027-03-03T02:30:05+00:00", "last_error": "disk full"}'
    )
    assert backups.due(on, now, tmp_path)
