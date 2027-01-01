import fcntl
from pathlib import Path

import httpx2 as httpx
import pytest
from procrastinate import testing

from folianto.config import get_settings
from folianto.models import User
from tests.helpers import USER_PASSWORD, login

NAME = "folianto-20270304T050607Z-manual.dump"


@pytest.fixture
def backup_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setenv("FOLIANTO_BACKUP_DIR", str(tmp_path))
    get_settings.cache_clear()
    return tmp_path


async def test_list_backups(admin_client: httpx.AsyncClient, backup_dir: Path) -> None:
    (backup_dir / NAME).write_bytes(b"PGDMP")
    partial = (backup_dir / "folianto-20270305T000000Z-scheduled.dump.partial").open("wb")
    fcntl.flock(partial, fcntl.LOCK_EX)  # a backup is being written
    (backup_dir / "status.json").write_text(
        '{"last_attempt": "2027-03-05T00:00:00+00:00", "last_success": '
        '"2027-03-04T05:06:07+00:00", "last_error": "disk full"}'
    )
    with partial:
        response = await admin_client.get("/api/v1/backups")
    assert response.status_code == 200
    assert response.json() == {
        "directory": str(backup_dir),
        "schedule": {
            "enabled": False,
            "frequency": "daily",
            "time": "02:30",
            "weekday": 6,
            "timezone": "UTC",
            "keep": 7,
        },
        "running": True,
        "last_attempt": "2027-03-05T00:00:00Z",
        "last_success": "2027-03-04T05:06:07Z",
        "last_error": "disk full",
        "backups": [{"name": NAME, "size": 5, "created": "2027-03-04T05:06:07Z", "kind": "manual"}],
    }


async def test_list_without_directory(
    admin_client: httpx.AsyncClient, backup_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FOLIANTO_BACKUP_DIR", str(backup_dir / "missing"))
    get_settings.cache_clear()
    body = (await admin_client.get("/api/v1/backups")).json()
    assert body["running"] is False
    assert body["backups"] == []


async def test_save_schedule(admin_client: httpx.AsyncClient, backup_dir: Path) -> None:
    schedule = {
        "enabled": True,
        "frequency": "weekly",
        "time": "23:15",
        "weekday": 0,
        "timezone": "Europe/Berlin",
        "keep": 4,
    }
    response = await admin_client.put("/api/v1/backups/schedule", json=schedule)
    assert response.status_code == 200
    assert response.json() == schedule
    assert (await admin_client.get("/api/v1/backups")).json()["schedule"] == schedule


@pytest.mark.parametrize(
    "change",
    [
        {"time": "24:00"},
        {"time": "2:30"},
        {"weekday": 7},
        {"keep": 0},
        {"timezone": "Mars/Olympus"},
        {"timezone": "../etc"},
        {"frequency": "hourly"},
    ],
)
async def test_save_schedule_rejects_invalid_values(
    admin_client: httpx.AsyncClient, change: dict[str, object]
) -> None:
    response = await admin_client.put("/api/v1/backups/schedule", json={"enabled": True, **change})
    assert response.status_code == 422


async def test_create_backup_queues_one_job(
    admin_client: httpx.AsyncClient, queue: testing.InMemoryConnector
) -> None:
    first = await admin_client.post("/api/v1/backups")
    assert first.status_code == 202
    assert first.json() == {"queued": True}
    assert (await admin_client.post("/api/v1/backups")).json() == {"queued": False}
    assert [job["task_name"] for job in queue.jobs.values()] == ["folianto.backup"]


async def test_download_backup(admin_client: httpx.AsyncClient, backup_dir: Path) -> None:
    (backup_dir / NAME).write_bytes(b"PGDMP")
    response = await admin_client.get(f"/api/v1/backups/{NAME}")
    assert response.status_code == 200
    assert response.content == b"PGDMP"
    assert response.headers["content-type"] == "application/octet-stream"
    assert NAME in response.headers["content-disposition"]


async def test_download_rejects_other_files(
    admin_client: httpx.AsyncClient, backup_dir: Path
) -> None:
    (backup_dir / "status.json").write_text("{}")
    for name in ("status.json", "folianto-20270101T000000Z-manual.dump", "..%2Fsecret"):
        assert (await admin_client.get(f"/api/v1/backups/{name}")).status_code == 404


async def test_delete_backup(admin_client: httpx.AsyncClient, backup_dir: Path) -> None:
    (backup_dir / NAME).write_bytes(b"PGDMP")
    assert (await admin_client.delete(f"/api/v1/backups/{NAME}")).status_code == 204
    assert not (backup_dir / NAME).exists()
    assert (await admin_client.delete(f"/api/v1/backups/{NAME}")).status_code == 404


async def test_backups_are_for_administrators_only(
    client: httpx.AsyncClient, reader: User, admin: User, backup_dir: Path
) -> None:
    (backup_dir / NAME).write_bytes(b"PGDMP")
    assert (await client.get("/api/v1/backups")).status_code == 401
    await login(client, "reader", USER_PASSWORD)
    assert (await client.get("/api/v1/backups")).status_code == 403
    assert (await client.post("/api/v1/backups")).status_code == 403
    assert (await client.put("/api/v1/backups/schedule", json={})).status_code == 403
    assert (await client.get(f"/api/v1/backups/{NAME}")).status_code == 403
    assert (await client.delete(f"/api/v1/backups/{NAME}")).status_code == 403
