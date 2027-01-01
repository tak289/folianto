from pathlib import Path
from typing import Any, cast

import httpx2 as httpx
from procrastinate import testing
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.pool import QueuePool
from starlette.types import Message, Receive, Scope, Send

from folianto.app import create_app
from folianto.config import get_settings
from folianto.db import get_engine
from folianto.indexing import index_document
from folianto.models import Document, Group, User
from folianto.scanner import scan_folder
from tests.helpers import ADMIN_PASSWORD, ENGLISH, GERMAN, USER_PASSWORD, login, make_pdf


async def create_library(
    http: httpx.AsyncClient, folder: Path, group_ids: list[int]
) -> dict[str, Any]:
    response = await http.post(
        "/api/v1/libraries",
        json={"name": "Manuals", "folders": [str(folder)], "group_ids": group_ids},
    )
    assert response.status_code == 201, response.text
    library: dict[str, Any] = response.json()
    return library


async def index_all(db: AsyncSession) -> None:
    from folianto.models import LibraryFolder

    for folder in await db.scalars(select(LibraryFolder)):
        await scan_folder(db, folder)
    for document in await db.scalars(select(Document)):
        await index_document(db, document)
    await db.commit()


async def test_library_administration(
    admin_client: httpx.AsyncClient, queue: testing.InMemoryConnector, tmp_path: Path
) -> None:
    http = admin_client
    library = await create_library(http, tmp_path, [])
    assert library["folders"][0]["path"] == str(tmp_path)
    assert [j["task_name"] for j in queue.jobs.values()] == ["folianto.scan_library"]

    invalid = await http.post("/api/v1/libraries", json={"name": "X", "folders": ["/nonexistent"]})
    assert invalid.status_code == 409
    assert (
        await http.post("/api/v1/libraries", json={"name": "X", "folders": []})
    ).status_code == 422

    (tmp_path / "more").mkdir()
    updated = await http.put(
        f"/api/v1/libraries/{library['id']}",
        json={"name": "Handbücher", "folders": [str(tmp_path), str(tmp_path / "more")]},
    )
    assert updated.status_code == 200
    assert len(updated.json()["folders"]) == 2
    bad = await http.put(f"/api/v1/libraries/{library['id']}", json={"name": "Y", "folders": ["x"]})
    assert bad.status_code == 409
    assert (
        await http.put("/api/v1/libraries/999", json={"name": "Y", "folders": [str(tmp_path)]})
    ).status_code == 404

    # The scan queued on creation is still waiting, so no second one is queued.
    assert (await http.post(f"/api/v1/libraries/{library['id']}/scan")).json() == {"queued": False}
    confirmed = await http.post(
        f"/api/v1/libraries/{library['id']}/scan", params={"allow_empty": True}
    )
    assert confirmed.json() == {"queued": True}
    assert (await http.post("/api/v1/libraries/999/scan")).status_code == 404
    assert (await http.delete(f"/api/v1/libraries/{library['id']}")).status_code == 204
    assert (await http.get("/api/v1/libraries")).json() == []


async def test_reader_sees_only_permitted_documents(
    admin_client: httpx.AsyncClient, db: AsyncSession, reader: User, tmp_path: Path
) -> None:
    http = admin_client
    readers = await db.scalar(select(Group).where(Group.name == "readers"))
    assert readers is not None
    make_pdf(tmp_path / "shared" / "washer.pdf", ["Inhalt", GERMAN], title="Waschmaschine")
    make_pdf(tmp_path / "private" / "coffee.pdf", [ENGLISH])
    shared = await create_library(http, tmp_path / "shared", [readers.id])
    await http.post(
        "/api/v1/libraries", json={"name": "Private", "folders": [str(tmp_path / "private")]}
    )
    await index_all(db)

    listing = (await http.get("/api/v1/libraries")).json()
    assert [(lib["name"], lib["document_count"]) for lib in listing] == [
        ("Manuals", 1),
        ("Private", 1),
    ]
    assert (await http.get("/api/v1/documents")).json()["total"] == 2

    await login(http, "reader", USER_PASSWORD)
    [visible] = (await http.get("/api/v1/libraries")).json()
    assert visible["id"] == shared["id"]
    assert visible["folders"] is None
    documents = (await http.get("/api/v1/documents")).json()
    assert documents["total"] == 1
    washer = documents["items"][0]
    assert (washer["title"], washer["page_count"], washer["language"]) == ("Waschmaschine", 2, "de")
    assert washer["metadata_title"] == "Waschmaschine"
    assert (await http.get(f"/api/v1/documents?library_id={shared['id'] + 1}")).json()["total"] == 0

    for filters, found in (
        ({"status": "indexed"}, 1),
        ({"status": "failed"}, 0),
        ({"q": "WASHER"}, 1),
        ({"q": " maschine "}, 1),
        ({"q": "wasch", "status": "indexed"}, 1),
        ({"q": "coffee"}, 0),
        ({"q": "%"}, 0),
    ):
        response = await http.get("/api/v1/documents", params=filters)
        assert response.json()["total"] == found, filters

    hits = (await http.get("/api/v1/search", params={"q": "Waschmaschine"})).json()["hits"]
    assert [(h["document"]["id"], h["page"]) for h in hits] == [(washer["id"], 2)]
    assert (await http.get("/api/v1/search", params={"q": "coffee"})).json()["hits"] == []
    for language, found in (("de", 1), ("en", 0)):
        params = {"q": "Waschmaschine", "language": language}
        result = (await http.get("/api/v1/search", params=params)).json()
        assert len(result["hits"]) == found
    assert (
        await http.get("/api/v1/search", params={"q": "Waschmaschine", "library_id": 999})
    ).json()["hits"] == []

    assert (await http.get(f"/api/v1/documents/{washer['id']}")).json()["path"] == "washer.pdf"
    coffee = await db.scalar(select(Document).where(Document.relative_path == "coffee.pdf"))
    assert coffee is not None
    assert (await http.get(f"/api/v1/documents/{coffee.id}")).status_code == 404
    assert (await http.get(f"/api/v1/documents/{coffee.id}/file")).status_code == 404

    pdf = await http.get(f"/api/v1/documents/{washer['id']}/file")
    assert pdf.status_code == 200
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.content == (tmp_path / "shared" / "washer.pdf").read_bytes()
    part = await http.get(f"/api/v1/documents/{washer['id']}/file", headers={"Range": "bytes=0-4"})
    assert (part.status_code, part.content) == (206, b"%PDF-")

    # The reader may read one of the two libraries; only its documents are counted.
    assert (await http.get("/api/v1/info")).json()["documents"] == 1

    (tmp_path / "shared" / "washer.pdf").unlink()
    assert (await http.get(f"/api/v1/documents/{washer['id']}/file")).status_code == 404

    await login(http, "admin", ADMIN_PASSWORD)
    info = (await http.get("/api/v1/info")).json()
    assert info["documents"] == 2


async def test_document_outside_folder_is_not_served(
    admin_client: httpx.AsyncClient, db: AsyncSession, tmp_path: Path
) -> None:
    make_pdf(tmp_path / "lib" / "a.pdf", [GERMAN])
    await create_library(admin_client, tmp_path / "lib", [])
    await index_all(db)
    document = await db.scalar(select(Document))
    assert document is not None
    document.relative_path = "../outside.pdf"
    await db.commit()
    assert (await admin_client.get(f"/api/v1/documents/{document.id}/file")).status_code == 404


async def test_downloads_do_not_hold_a_database_connection(
    db: AsyncSession, admin_client: httpx.AsyncClient, tmp_path: Path
) -> None:
    """Slow clients would otherwise use up the connection pool."""
    make_pdf(tmp_path / "a.pdf", [ENGLISH])
    await create_library(admin_client, tmp_path, [])
    await index_all(db)
    document_id = await db.scalar(select(Document.id))
    await db.close()
    pool = cast(QueuePool, get_engine().pool)
    connections: list[int] = []
    app = create_app(get_settings())

    async def observe(scope: Scope, receive: Receive, send: Send) -> None:
        async def observed_send(message: Message) -> None:
            if message["type"] == "http.response.body":
                connections.append(pool.checkedout())
            await send(message)

        await app(scope, receive, observed_send)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=observe),
        base_url="http://testserver",
        cookies=admin_client.cookies,
    ) as http:
        response = await http.get(f"/api/v1/documents/{document_id}/file")
    assert response.status_code == 200
    assert connections and set(connections) == {0}
