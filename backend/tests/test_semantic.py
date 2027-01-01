import json
import logging
from collections.abc import Sequence
from pathlib import Path

import httpx2 as httpx
import pytest
from procrastinate import testing
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import jobs, search, semantic
from folianto.config import Settings
from folianto.indexing import index_document
from folianto.models import Document, LibraryFolder
from folianto.scanner import scan_folder
from folianto.search import SearchMode
from folianto.semantic import OpenAIEmbedder, SemanticSearchError
from tests.helpers import FakeEmbedder, indexed_library, make_pdf

# ---- embedding client --------------------------------------------------------------------


def embeddings_service(requests: list[httpx.Request], *, status: int = 200) -> httpx.AsyncClient:
    def handle(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        body = json.loads(request.content)
        # Answer out of order: the client must sort by index.
        data = [{"index": i, "embedding": [float(i), 1.0]} for i in range(len(body["input"]))]
        return httpx.Response(status, json={"data": list(reversed(data))})

    return httpx.AsyncClient(transport=httpx.MockTransport(handle))


async def test_openai_embedder() -> None:
    requests: list[httpx.Request] = []
    client = OpenAIEmbedder(
        "http://ollama:11434/v1/", "bge-m3", "key", http=embeddings_service(requests)
    )
    assert await client.embed(["a", "b"]) == [[0.0, 1.0], [1.0, 1.0]]
    [request] = requests
    assert str(request.url) == "http://ollama:11434/v1/embeddings"
    assert request.headers["authorization"] == "Bearer key"
    assert json.loads(request.content) == {"model": "bge-m3", "input": ["a", "b"]}


async def test_openai_embedder_errors() -> None:
    failing = OpenAIEmbedder("http://x/v1", "m", http=embeddings_service([], status=500))
    with pytest.raises(SemanticSearchError, match="embedding service failed"):
        await failing.embed(["a"])

    def too_long(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="input is too large to process")

    for service in (
        embeddings_service([], status=400),
        httpx.AsyncClient(transport=httpx.MockTransport(too_long)),
    ):
        with pytest.raises(semantic.TextRejectedError):
            await OpenAIEmbedder("http://x/v1", "m", http=service).embed(["a"])

    def short(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": []})

    wrong = OpenAIEmbedder(
        "http://x/v1", "m", http=httpx.AsyncClient(transport=httpx.MockTransport(short))
    )
    with pytest.raises(SemanticSearchError, match="wrong number"):
        await wrong.embed(["a"])


async def test_openai_embedder_without_client(monkeypatch: pytest.MonkeyPatch) -> None:
    requests: list[httpx.Request] = []
    service = embeddings_service(requests)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: service)
    assert await OpenAIEmbedder("http://x/v1", "m").embed(["a"]) == [[0.0, 1.0]]
    assert "authorization" not in requests[0].headers


def test_embedder_from_settings() -> None:
    assert semantic.embedder(Settings()) is None
    configured = semantic.embedder(
        Settings(embedding_url="http://x/v1", embedding_api_key=SecretStr("k"))
    )
    assert isinstance(configured, OpenAIEmbedder)
    assert (configured.url, configured.model) == ("http://x/v1/embeddings", "bge-m3")


def test_shorten() -> None:
    assert semantic.shorten("a  b\nc") == "a b c"
    assert semantic.shorten("word " * 100, 12) == "word word …"


def test_fuse_combines_rankings() -> None:
    textual = [search.PageHit(1, 1, 0.9, "t1"), search.PageHit(2, 1, 0.5, "t2")]
    similar = [semantic.SimilarPage(3, 1, 0.9, "s3"), semantic.SimilarPage(2, 1, 0.8, "s2")]
    fused = search.fuse(textual, similar)
    assert [(h.document_id, h.match, h.snippet) for h in fused] == [
        (2, "both", "t2"),
        (1, "text", "t1"),
        (3, "semantic", "s3"),
    ]
    assert fused[0].rank == pytest.approx(1 / 62 + 1 / 62)


# ---- with pgvector -----------------------------------------------------------------------


@pytest.fixture
async def vector_db(db: AsyncSession) -> AsyncSession:
    if not await semantic.vector_available(db):
        pytest.skip("pgvector is not installed on the test database server")
    await db.execute(text("DROP TABLE IF EXISTS page_embeddings"))
    await db.commit()
    return db


async def embedded_library(db: AsyncSession, folder: Path, embedder: FakeEmbedder) -> int:
    library_id = await indexed_library(db, folder, [])
    await semantic.ensure_schema(db, embedder)
    await db.commit()
    for document_id in await semantic.pending_document_ids(db):
        await semantic.embed_document(document_id, embedder, 4000)
    return library_id


async def test_ensure_schema(vector_db: AsyncSession, tmp_path: Path) -> None:
    db = vector_db
    assert not await semantic.ready(db)
    assert await semantic.ensure_schema(db, FakeEmbedder(4)) == 4
    assert await semantic.ready(db)
    assert await semantic.table_dimensions(db) == 4
    await embedded_library(db, tmp_path, FakeEmbedder(4))
    count = text("SELECT count(*) FROM page_embeddings")
    assert await db.scalar(count) == 3

    # Same model: nothing changes. Another model with the same dimension: recomputed.
    await semantic.ensure_schema(db, FakeEmbedder(4))
    assert await db.scalar(count) == 3
    await semantic.ensure_schema(db, FakeEmbedder(4, model="other"))
    assert await db.scalar(count) == 0
    # Another dimension: the table is replaced.
    assert await semantic.ensure_schema(db, FakeEmbedder(6)) == 6
    assert await semantic.table_dimensions(db) == 6


async def test_embedding_skips_empty_pages_and_cascades(
    vector_db: AsyncSession, tmp_path: Path
) -> None:
    db = vector_db
    make_pdf(tmp_path / "partly-scanned.pdf", ["", "Kaffee"])
    embedder = FakeEmbedder()
    await embedded_library(db, tmp_path, embedder)
    assert await semantic.pending_document_ids(db) == []
    assert ["Kaffee\n"] in embedder.calls
    assert await semantic.embed_document(1, embedder, 4000) == 0

    document = await db.scalar(select(Document).where(Document.relative_path == "washer.pdf"))
    assert document is not None
    await index_document(db, document)  # pages are replaced, embeddings go with them
    assert await semantic.pending_document_ids(db) == [document.id]


class PickyEmbedder(FakeEmbedder):
    """Accepts only short batches without the text ``refused``."""

    def __init__(self, max_chars: int, refused: str = "-") -> None:
        super().__init__()
        self.max_chars = max_chars
        self.refused = refused

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if any(len(value) > self.max_chars or self.refused in value for value in texts):
            raise semantic.TextRejectedError("too long")
        return await super().embed(texts)


async def prepared_document(db: AsyncSession, folder: Path, pages: list[str]) -> int:
    """An indexed document with these pages, without embeddings. Returns its number."""
    await embedded_library(db, folder, FakeEmbedder())
    make_pdf(folder / "pages.pdf", pages)
    [library_folder] = await db.scalars(select(LibraryFolder))
    [document_id] = (await scan_folder(db, library_folder)).to_index
    document = await db.get_one(Document, document_id)
    await index_document(db, document)
    await db.commit()
    return document_id


EMBEDDINGS = text(
    "SELECT number, embedding IS NOT NULL FROM page_embeddings WHERE document_id = :id ORDER BY 1"
)


async def embeddings(db: AsyncSession, document_id: int) -> list[tuple[int, bool]]:
    rows = (await db.execute(EMBEDDINGS, {"id": document_id})).all()
    await db.commit()
    return [(number, present) for number, present in rows]


async def test_rejected_texts_are_shortened_or_skipped(
    vector_db: AsyncSession, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    db = vector_db
    document_id = await prepared_document(db, tmp_path, ["Kaffee", "4711 " * 200, "bad Kaffee"])
    embedder = PickyEmbedder(300, refused="bad")
    assert await semantic.embed_document(document_id, embedder, 4000) == 3
    assert await embeddings(db, document_id) == [(1, True), (2, True), (3, False)]
    assert max(len(value) for call in embedder.calls for value in call) > 200
    assert "does not accept the text of these pages" in caplog.text
    # The rejected page is not tried again, and searches leave it out.
    assert await semantic.pending_document_ids(db) == []
    found = await semantic.similar_pages(db, [0, 1, 0, 0], [1], limit=10)
    assert (document_id, 1) in [(page.document_id, page.page) for page in found]
    assert (document_id, 3) not in [(page.document_id, page.page) for page in found]


async def test_service_that_rejects_everything(vector_db: AsyncSession, tmp_path: Path) -> None:
    document_id = await prepared_document(vector_db, tmp_path, ["Kaffee"])
    with pytest.raises(semantic.TextRejectedError):
        await semantic.embed_document(document_id, PickyEmbedder(0), 4000)
    assert await semantic.pending_document_ids(vector_db) == [document_id]


async def test_finished_batches_survive_a_failure(
    vector_db: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = vector_db
    monkeypatch.setattr(semantic, "BATCH_SIZE", 1)
    document_id = await prepared_document(db, tmp_path, ["Kaffee", "broken", "Auto"])

    class Failing(FakeEmbedder):
        async def embed(self, texts: Sequence[str]) -> list[list[float]]:
            if "broken" in texts[0]:
                raise SemanticSearchError("service stopped")
            return await super().embed(texts)

    with pytest.raises(SemanticSearchError, match="service stopped"):
        await semantic.embed_document(document_id, Failing(), 4000)
    assert await embeddings(db, document_id) == [(1, True)]


async def test_embedding_of_replaced_text_is_dropped(
    vector_db: AsyncSession, tmp_path: Path
) -> None:
    db = vector_db
    document_id = await prepared_document(db, tmp_path, ["Kaffee", "Auto"])

    class Slow(FakeEmbedder):
        async def embed(self, texts: Sequence[str]) -> list[list[float]]:
            await db.execute(
                text("UPDATE pages SET text = 'new' WHERE document_id = :id AND number = 1"),
                {"id": document_id},
            )
            await db.commit()
            return await super().embed(texts)

    await semantic.embed_document(document_id, Slow(), 4000)
    assert await embeddings(db, document_id) == [(2, True)]


async def test_table_of_older_versions_accepts_skipped_pages(vector_db: AsyncSession) -> None:
    db = vector_db
    await semantic.ensure_schema(db, FakeEmbedder())
    await db.execute(text("ALTER TABLE page_embeddings ALTER embedding SET NOT NULL"))
    await semantic.ensure_schema(db, FakeEmbedder())
    assert await db.scalar(semantic.REQUIRED_EMBEDDING_SQL) is False


@pytest.mark.parametrize("mode", [SearchMode.HYBRID, SearchMode.SEMANTIC, SearchMode.TEXT])
async def test_pages_of_results_fit_together(
    vector_db: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: SearchMode
) -> None:
    db = vector_db
    monkeypatch.setattr(search, "POOL", 6)
    embedder = FakeEmbedder()
    make_pdf(
        tmp_path / "mixed.pdf",
        ["Kaffee " * n + "Auto " * (9 - n) + f"Seite{n} " + "filter " * (n % 3) for n in range(9)],
    )
    library_id = await embedded_library(db, tmp_path, embedder)

    async def hits(offset: int, limit: int) -> list[search.PageHit]:
        return await search.find_pages(
            db, "Kaffee", [library_id], mode=mode, embedder=embedder, offset=offset, limit=limit
        )

    everything = await hits(0, 100)
    assert len({(hit.document_id, hit.page) for hit in everything}) == len(everything) >= 6
    assert all(hit.snippet for hit in everything)
    paged = [hit for offset in range(0, 15, 2) for hit in await hits(offset, 2)]
    assert paged == everything


async def test_search_by_meaning(vector_db: AsyncSession, tmp_path: Path) -> None:
    db = vector_db
    embedder = FakeEmbedder()
    library_id = await embedded_library(db, tmp_path, embedder)
    washer = await db.scalar(select(Document).where(Document.relative_path == "washer.pdf"))
    assert washer is not None

    # No word of the query occurs in the documents, but the meaning matches.
    hits = await search.find_pages(
        db, "laundry", [library_id], mode=SearchMode.SEMANTIC, embedder=embedder, limit=1
    )
    assert [(h.document_id, h.page, h.match) for h in hits] == [(washer.id, 2, "semantic")]
    assert hits[0].snippet.startswith("Bedienungsanleitung für die Waschmaschine")
    assert (
        await search.find_pages(
            db, "laundry", [library_id], mode=SearchMode.SEMANTIC, embedder=embedder, offset=3
        )
        == []
    )

    # Hybrid is the default: full-text hits first, related pages after them.
    hybrid = await search.find_pages(db, "Trommel", [library_id], embedder=embedder)
    assert (hybrid[0].document_id, hybrid[0].page, hybrid[0].match) == (washer.id, 2, "both")
    assert "\x02Trommel\x03" in hybrid[0].snippet
    assert {h.match for h in hybrid[1:]} == {"semantic"}

    # Filters apply to both parts.
    english = await search.find_pages(db, "Trommel", [library_id], embedder=embedder, language="en")
    assert english and all(h.document_id != washer.id for h in english)
    assert await search.find_pages(db, " ", [library_id], embedder=embedder) == []
    assert await search.find_pages(db, "x", [], mode=SearchMode.SEMANTIC, embedder=embedder) == []
    text_only = await search.find_pages(db, "Trommel", [library_id], embedder=None)
    assert [h.match for h in text_only] == ["text"]


async def test_semantic_search_unavailable(
    vector_db: AsyncSession, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    db = vector_db
    library_id = await indexed_library(db, tmp_path, [])
    with pytest.raises(SemanticSearchError, match="not configured"):
        await search.find_pages(db, "x", [library_id], mode=SearchMode.SEMANTIC)
    # Configured, but the table does not exist yet: full text only.
    hits = await search.find_pages(db, "Trommel", [library_id], embedder=FakeEmbedder())
    assert [h.match for h in hits] == ["text"]

    class Broken(FakeEmbedder):
        async def embed(self, texts):  # type: ignore[no-untyped-def]
            if texts == ["Trommel"]:
                raise SemanticSearchError("down")
            return await super().embed(texts)

    await semantic.ensure_schema(db, Broken())
    caplog.set_level(logging.WARNING, logger="folianto.search")
    hits = await search.find_pages(db, "Trommel", [library_id], embedder=Broken())
    assert [h.match for h in hits] == ["text"]
    assert "using full-text search" in caplog.text
    with pytest.raises(SemanticSearchError):
        await search.find_pages(
            db, "Trommel", [library_id], mode=SearchMode.SEMANTIC, embedder=Broken()
        )


async def test_search_api_modes(
    admin_client: httpx.AsyncClient,
    vector_db: AsyncSession,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http, db = admin_client, vector_db
    response = await http.get("/api/v1/search", params={"q": "laundry", "mode": "semantic"})
    assert response.status_code == 400
    assert "not configured" in response.json()["detail"]

    embedder = FakeEmbedder()
    await embedded_library(db, tmp_path, embedder)

    # A failure of the service is not the caller's mistake.
    monkeypatch.setattr(
        semantic,
        "embedder",
        lambda settings: OpenAIEmbedder(
            "http://x/v1", "m", http=embeddings_service([], status=500)
        ),
    )
    response = await http.get("/api/v1/search", params={"q": "laundry", "mode": "semantic"})
    assert response.status_code == 503

    monkeypatch.setattr(semantic, "embedder", lambda settings: embedder)
    response = await http.get("/api/v1/search", params={"q": "laundry", "mode": "semantic"})
    assert response.status_code == 200
    first = response.json()["hits"][0]
    assert (first["page"], first["match"]) == (2, "semantic")
    response = await http.get("/api/v1/search", params={"q": "Trommel"})
    assert response.json()["hits"][0]["match"] == "both"


async def test_jobs_embed_documents(
    vector_db: AsyncSession,
    queue: testing.InMemoryConnector,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = vector_db
    embedder = FakeEmbedder()
    monkeypatch.setattr(semantic, "embedder", lambda settings: embedder)
    make_pdf(tmp_path / "washer.pdf", ["Waschmaschine"])
    from folianto import libraries

    library = await libraries.save_library(
        db, None, name="M", description="", folders=[str(tmp_path)], group_ids=[]
    )
    await db.commit()
    await jobs.prepare_semantic_search()
    async with jobs.app.open_async():
        await jobs.scan_library(library.id)
        [index_job] = queue.jobs.values()
        await jobs.index(**index_job["args"])
        embed_jobs = [j for j in queue.jobs.values() if j["task_name"] == "folianto.embed_document"]
        assert len(embed_jobs) == 1
        await jobs.embed_task(**embed_jobs[0]["args"])
        await jobs.embed_task(999)
        await jobs.defer_embedding(5)
        await jobs.defer_embedding(5)
    db.expire_all()
    assert await semantic.pending_document_ids(db) == []
    assert len([j for j in queue.jobs.values() if j["args"] == {"document_id": 5}]) == 1


async def test_periodic_scan_queues_missing_embeddings(
    vector_db: AsyncSession,
    queue: testing.InMemoryConnector,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db = vector_db
    embedder = FakeEmbedder()
    await indexed_library(db, tmp_path, [])
    monkeypatch.setattr(semantic, "embedder", lambda settings: embedder)
    # The embedding service was down when the worker started: the table is created now.
    async with jobs.app.open_async():
        await jobs.scan_all(0)
    embed_jobs = [j for j in queue.jobs.values() if j["task_name"] == "folianto.embed_document"]
    assert len(embed_jobs) == 2


async def test_prepare_semantic_search(
    vector_db: AsyncSession, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    db = vector_db
    monkeypatch.setattr(semantic, "embedder", lambda settings: None)
    assert await jobs.prepare_semantic_search() is False
    await jobs.embed_task(1)  # switched off: nothing to do

    class Down(FakeEmbedder):
        async def embed(self, texts):  # type: ignore[no-untyped-def]
            raise SemanticSearchError("connection refused")

    monkeypatch.setattr(semantic, "embedder", lambda settings: Down())
    caplog.set_level(logging.ERROR, logger="folianto.jobs")
    assert await jobs.prepare_semantic_search() is False
    assert "semantic search is not available" in caplog.text

    monkeypatch.setattr(semantic, "embedder", lambda settings: FakeEmbedder())
    assert await jobs.prepare_semantic_search() is True
    assert await semantic.ready(db)


@pytest.fixture
def prefer_index(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the index for the small test library, as for a large collection."""
    monkeypatch.setattr(semantic, "EXACT_PAGES", 0)


@pytest.mark.usefixtures("prefer_index")
async def test_similar_pages_uses_the_index(
    vector_db: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = vector_db
    embedder = FakeEmbedder()
    library_id = await embedded_library(db, tmp_path, embedder)
    [vector] = await embedder.embed(["espresso"])
    exact = await db.execute(
        text(semantic.EXACT_SQL),
        {
            "query": semantic.vector_literal(vector),
            "library_ids": [library_id],
            "document_id": None,
            "language": None,
            "limit": 2,
            "snippet_chars": 10,
        },
    )
    expected = [(row.document_id, row.number) for row in exact]
    await db.execute(text("SET LOCAL enable_seqscan = off"))
    monkeypatch.setattr(semantic, "EXACT_SQL", "SELECT 1 / 0")  # must not be needed
    pages = await semantic.similar_pages(db, vector, [library_id], limit=2)
    assert [(page.document_id, page.page) for page in pages] == expected
    distance = "embedding <=> CAST(:query AS vector(4))"
    plan = await db.scalars(
        text("EXPLAIN " + semantic.NEAREST_SQL.format(distance=distance, filter=semantic._FILTER)),
        {
            "query": semantic.vector_literal(vector),
            "library_ids": [library_id],
            "document_id": None,
            "language": None,
            "limit": 2,
            "candidates": 200,
            "snippet_chars": 10,
        },
    )
    assert "Index Scan using ix_page_embeddings_embedding" in "\n".join(plan)


@pytest.mark.usefixtures("prefer_index")
async def test_similar_pages_compares_all_if_the_index_finds_too_few(
    vector_db: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The nearest pages can all be in libraries that the user may not read."""
    db = vector_db
    embedder = FakeEmbedder()
    library_id = await embedded_library(db, tmp_path, embedder)
    monkeypatch.setattr(semantic, "MIN_CANDIDATES", 1)
    monkeypatch.setattr(semantic, "MAX_CANDIDATES", 1)
    [vector] = await embedder.embed(["espresso"])
    [washer] = await semantic.similar_pages(db, vector, [library_id], limit=1, language="de")
    assert washer.similarity < 0.9


@pytest.mark.parametrize(
    ("dimensions", "expression"),
    [
        (2000, ("vector(2000)", "vector_cosine_ops")),
        (2001, ("halfvec(2001)", "halfvec_cosine_ops")),
        (4000, ("halfvec(4000)", "halfvec_cosine_ops")),
        (4001, None),
    ],
)
def test_indexed_expression(dimensions: int, expression: tuple[str, str] | None) -> None:
    assert semantic.indexed_expression(dimensions) == expression


@pytest.mark.parametrize("dimensions", [2560, 4096])
async def test_large_models_work(
    vector_db: AsyncSession, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, dimensions: int
) -> None:
    """With an index in half precision (pgvector 0.7), or without one."""
    embedder = FakeEmbedder(dimensions)
    monkeypatch.setattr(semantic, "embedder", lambda settings: embedder)
    assert await jobs.prepare_semantic_search() is True
    library_id = await embedded_library(vector_db, tmp_path, embedder)
    [vector] = await embedder.embed(["espresso"])
    [page] = await semantic.similar_pages(vector_db, vector, [library_id], limit=1)
    monkeypatch.setattr(semantic, "EXACT_PAGES", 0)
    # The index stores half precision numbers, so only the page is compared.
    [nearest] = await semantic.similar_pages(vector_db, vector, [library_id], limit=1)
    assert (nearest.document_id, nearest.page) == (page.document_id, page.page)
    assert page.snippet.startswith("Operating instructions")


async def test_database_errors_do_not_stop_the_start(
    vector_db: AsyncSession, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    monkeypatch.setattr(semantic, "embedder", lambda settings: FakeEmbedder(20_000))
    assert await jobs.prepare_semantic_search() is False
    assert "semantic search is not available" in caplog.text


async def test_ensure_schema_errors(
    vector_db: AsyncSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    db = vector_db
    await db.execute(text("CREATE ROLE folianto_plain LOGIN"))
    await db.execute(text("DROP EXTENSION IF EXISTS vector CASCADE"))
    await db.execute(text("SET ROLE folianto_plain"))
    try:
        with pytest.raises(SemanticSearchError, match="CREATE EXTENSION vector"):
            await semantic.ensure_schema(db, FakeEmbedder())
    finally:
        await db.execute(text("RESET ROLE"))
        await db.execute(text("DROP ROLE folianto_plain"))
        await db.rollback()

    async def missing(db: AsyncSession) -> bool:
        return False

    monkeypatch.setattr(semantic, "vector_available", missing)
    with pytest.raises(SemanticSearchError, match="pgvector is not installed"):
        await semantic.ensure_schema(db, FakeEmbedder())
