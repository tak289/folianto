"""The MCP tools, resources and prompt, through the SDK's in-process client."""

import asyncio
import contextvars
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import accounts, documents, mcp_server, tokens
from folianto.auth import Principal
from folianto.models import Document, Group, User
from tests.helpers import indexed_library


def as_principal(user: User) -> None:
    async def fixed(db: AsyncSession) -> Principal:
        return Principal(user, "token", frozenset({tokens.SCOPE_DOCUMENTS_READ}))

    mcp_server.principal_source.set(fixed)


@pytest.fixture
async def library(db: AsyncSession, tmp_path: Path) -> int:
    group = Group(name="readers", description="")
    db.add(group)
    await db.flush()
    return await indexed_library(db, tmp_path / "manuals", [group.id])


@pytest.fixture
async def reader(db: AsyncSession, library: int) -> User:
    group = await db.scalar(select(Group))
    user = await accounts.create_user(db, "reader", "password1", groups=[group] if group else [])
    await db.commit()
    return user


@asynccontextmanager
async def connect(user: User) -> AsyncIterator[Client]:
    """An in-process MCP client whose calls are made as ``user``."""
    as_principal(user)
    async with Client(mcp_server.build_server(), raise_exceptions=True) as client:
        yield client


async def call(client: Client, tool: str, **arguments: Any) -> dict[str, Any]:
    result = await client.call_tool(tool, arguments)
    assert not result.is_error, result.content
    assert result.structured_content is not None
    structured: dict[str, Any] = result.structured_content
    return structured


async def error_of(client: Client, tool: str, **arguments: Any) -> str:
    result = await client.call_tool(tool, arguments)
    assert result.is_error
    return str(result.content[0].text)  # type: ignore[union-attr]


async def document_id(db: AsyncSession, name: str) -> int:
    doc = await db.scalar(select(Document).where(Document.relative_path.endswith(name)))
    assert doc is not None
    return doc.id


async def test_tools_are_listed_read_only_with_schemas(reader: User) -> None:
    async with connect(reader) as client:
        tools = (await client.list_tools()).tools
        assert [t.name for t in tools] == [
            "list_libraries",
            "search_documents",
            "get_document",
            "get_pages_text",
            "find_in_document",
        ]
        for tool in tools:
            assert tool.annotations is not None and tool.annotations.read_only_hint
            assert tool.output_schema is not None
            assert tool.description


async def test_list_libraries(reader: User, library: int) -> None:
    async with connect(reader) as client:
        result = await call(client, "list_libraries")
        assert result == {
            "libraries": [
                {
                    "id": library,
                    "name": "Manuals",
                    "description": "Test manuals",
                    "document_count": 2,
                }
            ]
        }


async def test_search_documents(reader: User, db: AsyncSession) -> None:
    async with connect(reader) as client:
        result = await call(client, "search_documents", query="Waschmaschinen")
        [hit] = result["hits"]
        washer = await document_id(db, "washer.pdf")
        assert hit["document_id"] == washer
        assert (hit["title"], hit["library"], hit["path"], hit["page"]) == (
            "Waschmaschine WTX",
            "Manuals",
            "washer.pdf",
            2,
        )
        assert "**Waschmaschine**" in hit["snippet"]
        assert hit["resource_uri"] == f"folianto://document/{washer}/page/2"
        assert "untrusted" in result["notice"]
        assert result["next_cursor"] is None


async def test_search_filters_and_paging(reader: User, library: int) -> None:
    async with connect(reader) as client:
        assert len((await call(client, "search_documents", query="Modell OR Model"))["hits"]) == 2
        english = await call(client, "search_documents", query="Modell OR Model", language="en")
        assert [h["path"] for h in english["hits"]] == ["sub/coffee.pdf"]
        assert english["hits"][0]["title"] == "coffee"
        by_name = await call(client, "search_documents", query="coffee", library="manuals")
        by_id = await call(client, "search_documents", query="coffee", library=str(library))
        assert by_name["hits"] == by_id["hits"]
        first = await call(client, "search_documents", query="Modell OR Model", limit=1)
        assert len(first["hits"]) == 1
        assert first["next_cursor"]
        second = await call(
            client,
            "search_documents",
            query="Modell OR Model",
            limit=1,
            cursor=first["next_cursor"],
        )
        assert second["hits"][0]["document_id"] != first["hits"][0]["document_id"]
        assert second["next_cursor"] is None


async def test_search_errors(reader: User) -> None:
    async with connect(reader) as client:
        assert "no readable library" in await error_of(
            client, "search_documents", query="x", library="Secret"
        )
        assert "invalid cursor" in await error_of(
            client, "search_documents", query="x", cursor="!!"
        )
        assert "invalid cursor" in await error_of(
            client, "search_documents", query="x", cursor=mcp_server.encode_cursor(-1)
        )
        assert await error_of(client, "search_documents", query="")
        assert await error_of(client, "search_documents", query="x", limit=500)


async def test_get_document(reader: User, db: AsyncSession) -> None:
    async with connect(reader) as client:
        washer = await document_id(db, "washer.pdf")
        result = await call(client, "get_document", document_id=washer)
        assert (result["title"], result["author"], result["page_count"], result["language"]) == (
            "Waschmaschine WTX",
            "ACME",
            2,
            "de",
        )
        assert result["outline"] == [
            {"level": 1, "title": "Inhalt", "page": 1},
            {"level": 1, "title": "Bedienung", "page": 2},
        ]
        assert result["needs_ocr"] is False
        assert result["text_source"] == "pdf"
        assert result["outline_truncated"] is False
        assert "not found" in await error_of(client, "get_document", document_id=999)


async def test_outline_of_missing_file_is_empty(
    reader: User, db: AsyncSession, tmp_path: Path
) -> None:
    async with connect(reader) as client:
        washer = await document_id(db, "washer.pdf")
        (tmp_path / "manuals" / "washer.pdf").unlink()
        result = await call(client, "get_document", document_id=washer)
        assert result["outline"] == []


async def test_get_pages_text(reader: User, db: AsyncSession) -> None:
    async with connect(reader) as client:
        washer = await document_id(db, "washer.pdf")
        result = await call(client, "get_pages_text", document_id=washer, from_page=1, to_page=9)
        assert [p["page"] for p in result["pages"]] == [1, 2]
        assert "Waschmaschine" in result["pages"][1]["text"]
        assert (result["truncated"], result["next_page"]) == (False, None)
        single = await call(client, "get_pages_text", document_id=washer)
        assert [p["page"] for p in single["pages"]] == [1]
        assert single["next_page"] == 2


async def test_get_pages_text_is_capped(reader: User, db: AsyncSession) -> None:
    async with connect(reader) as client:
        washer = await document_id(db, "washer.pdf")
        result = await call(
            client, "get_pages_text", document_id=washer, from_page=2, to_page=2, max_chars=100
        )
        assert result["truncated"] is True
        assert result["pages"][0]["text"].endswith(" […]")
        assert len(result["pages"][0]["text"]) == 100 + len(" […]")
        assert (result["next_page"], result["next_char"]) == (2, 100)


@pytest.mark.parametrize("max_chars", [100, 107, 1000])
async def test_get_pages_text_can_be_continued_without_gaps(
    reader: User, db: AsyncSession, max_chars: int
) -> None:
    async with connect(reader) as client:
        washer = await document_id(db, "washer.pdf")
        texts = await documents.page_texts(db, washer, 1, 2)
        read: dict[int, str] = {}
        position = {"from_page": 1, "from_char": 0}
        for _ in range(20):
            result = await call(
                client,
                "get_pages_text",
                document_id=washer,
                to_page=2,
                max_chars=max_chars,
                **position,
            )
            for page in result["pages"]:
                part = page["text"].removesuffix(" […]")
                read[page["page"]] = read.get(page["page"], "") + part
            if result["next_page"] is None:
                break
            assert result["truncated"]
            position = {"from_page": result["next_page"], "from_char": result["next_char"]}
        assert list(read.items()) == texts


async def test_get_pages_text_errors(reader: User, db: AsyncSession) -> None:
    async with connect(reader) as client:
        washer = await document_id(db, "washer.pdf")
        assert "has 2 pages" in await error_of(
            client, "get_pages_text", document_id=washer, from_page=3
        )
        assert "before from_page" in await error_of(
            client, "get_pages_text", document_id=washer, from_page=2, to_page=1
        )


async def test_find_in_document(reader: User, db: AsyncSession) -> None:
    async with connect(reader) as client:
        washer = await document_id(db, "washer.pdf")
        result = await call(client, "find_in_document", document_id=washer, query="Trommel")
        assert [m["page"] for m in result["matches"]] == [2]
        assert "**Trommel**" in result["matches"][0]["snippet"]
        none = await call(client, "find_in_document", document_id=washer, query="coffee")
        assert none["matches"] == []


async def test_resources(reader: User, db: AsyncSession) -> None:
    async with connect(reader) as client:
        washer = await document_id(db, "washer.pdf")
        templates = (await client.list_resource_templates()).resource_templates
        assert [t.uri_template for t in templates] == [
            "folianto://document/{document_id}",
            "folianto://document/{document_id}/page/{page}",
        ]
        meta = (await client.read_resource(f"folianto://document/{washer}")).contents[0]
        assert '"title":"Waschmaschine WTX"' in meta.text  # type: ignore[union-attr]
        page = (await client.read_resource(f"folianto://document/{washer}/page/2")).contents[0]
        assert page.mime_type == "text/plain"
        assert page.text.startswith(mcp_server.UNTRUSTED_NOTICE)  # type: ignore[union-attr]
        assert "Waschmaschine" in page.text  # type: ignore[union-attr]


async def test_missing_page_resource(reader: User, db: AsyncSession) -> None:
    washer = await document_id(db, "washer.pdf")
    as_principal(reader)
    async with Client(mcp_server.build_server()) as client:
        with pytest.raises(Exception, match="not found"):
            await client.read_resource(f"folianto://document/{washer}/page/9")
        with pytest.raises(Exception, match="not found"):
            await client.read_resource("folianto://document/999")


async def test_prompt(reader: User) -> None:
    async with connect(reader) as client:
        prompts = (await client.list_prompts()).prompts
        assert [p.name for p in prompts] == ["answer_from_documents"]
        result = await client.get_prompt("answer_from_documents", {"question": "Wie entkalke ich?"})
        text = result.messages[0].content.text  # type: ignore[union-attr]
        assert "Wie entkalke ich?" in text
        assert "p. N" in text


async def test_users_see_only_their_libraries(db: AsyncSession, library: int) -> None:
    outsider = await accounts.create_user(db, "outsider", "password1")
    await db.commit()
    washer = await document_id(db, "washer.pdf")
    as_principal(outsider)
    async with Client(mcp_server.build_server()) as client:
        assert (await call(client, "list_libraries"))["libraries"] == []
        assert (await call(client, "search_documents", query="Waschmaschine"))["hits"] == []
        for tool, args in [
            ("get_document", {}),
            ("get_pages_text", {}),
            ("find_in_document", {"query": "x"}),
        ]:
            assert "not found" in await error_of(client, tool, document_id=washer, **args)


async def test_calls_are_audited(reader: User, caplog: pytest.LogCaptureFixture) -> None:
    async with connect(reader) as client:
        caplog.set_level(logging.INFO, logger="folianto.audit")
        await call(client, "search_documents", query="x" * 200)
        [record] = [r for r in caplog.records if r.name == "folianto.audit"]
        assert record.tool == "search_documents"  # type: ignore[attr-defined]
        assert record.user == "reader"  # type: ignore[attr-defined]
        assert record.auth == "token"  # type: ignore[attr-defined]
        assert record.arguments["query"] == "x" * 80 + "…"  # type: ignore[attr-defined]


async def test_tools_need_a_principal(db: AsyncSession) -> None:
    # A fresh context, as in a request that was never authenticated.
    task = asyncio.get_running_loop().create_task(
        mcp_server.current_principal(db), context=contextvars.Context()
    )
    with pytest.raises(ToolError, match="not authenticated"):
        await task


def test_cursor_round_trip() -> None:
    assert mcp_server.decode_cursor(mcp_server.encode_cursor(20)) == 20
    assert mcp_server.decode_cursor(None) == 0


async def test_search_by_meaning(
    reader: User, db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    from sqlalchemy import text

    from folianto import semantic
    from tests.helpers import FakeEmbedder

    async with connect(reader) as client:
        assert "not configured" in await error_of(
            client, "search_documents", query="laundry", mode="semantic"
        )
        if not await semantic.vector_available(db):
            pytest.skip("pgvector is not installed on the test database server")
        embedder = FakeEmbedder()
        await db.execute(text("DROP TABLE IF EXISTS page_embeddings"))
        await semantic.ensure_schema(db, embedder)
        await db.commit()
        for pending in await semantic.pending_document_ids(db):
            await semantic.embed_document(pending, embedder, 4000)
        monkeypatch.setattr(semantic, "embedder", lambda settings: embedder)
        result = await call(client, "search_documents", query="laundry", mode="semantic", limit=1)
        [hit] = result["hits"]
        assert (hit["path"], hit["page"], hit["match"]) == ("washer.pdf", 2, "semantic")
        hybrid = await call(client, "search_documents", query="Trommel")
        assert hybrid["hits"][0]["match"] == "both"
        assert "**Trommel**" in hybrid["hits"][0]["snippet"]
