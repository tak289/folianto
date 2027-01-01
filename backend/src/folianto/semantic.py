"""Semantic search: page embeddings in PostgreSQL (pgvector), compared by meaning.

Embeddings come from an OpenAI-compatible ``/embeddings`` endpoint, such as Ollama,
llama.cpp or Text Embeddings Inference running next to Folianto. The embedding table is
managed here, not by Alembic, because the ``vector`` extension is optional; its dimension
follows the configured model.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

import httpx2 as httpx
from sqlalchemy import Row, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from folianto.config import Settings
from folianto.db import session_scope

log = logging.getLogger(__name__)

BATCH_SIZE = 16
SNIPPET_LENGTH = 240
# Limits of pgvector: the dimensions of its HNSW index for the types vector and halfvec.
MAX_VECTOR_INDEX = 2000
MAX_HALFVEC_INDEX = 4000
EXACT_PAGES = 5000  # comparing this many embeddings takes a few hundredths of a second
MIN_CANDIDATES = 200
MAX_CANDIDATES = 1000  # limit of hnsw.ef_search
# Answers about the text itself. Others (wrong key, unknown model, overload) concern all texts.
TEXT_REJECTED = {400, 413, 422}
MIN_CHARS = 100  # a text is not shortened below this length
PROBE = "dimension probe"


class SemanticSearchError(Exception):
    """Semantic search is not possible; by itself: the embedding service failed."""


class NotConfiguredError(SemanticSearchError):
    """Semantic search is switched off, or its table does not exist (yet)."""


class TextRejectedError(SemanticSearchError):
    """The embedding service does not accept a text, usually because it is too long."""


class Embedder(Protocol):
    model: str

    async def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class OpenAIEmbedder:
    """Client for an OpenAI-compatible embeddings endpoint."""

    def __init__(
        self,
        url: str,
        model: str,
        api_key: str | None = None,
        http: httpx.AsyncClient | None = None,
    ) -> None:
        self.url = url.rstrip("/") + "/embeddings"
        self.model = model
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._http = http

    async def embed(self, texts: Sequence[str]) -> list[list[float]]:
        """One vector per text, in order."""
        body = {"model": self.model, "input": list(texts)}
        try:
            if self._http is not None:
                response = await self._http.post(self.url, json=body, headers=self._headers)
            else:
                async with httpx.AsyncClient(timeout=120) as http:
                    response = await http.post(self.url, json=body, headers=self._headers)
            # llama.cpp answers 500 "input is too large to process".
            if response.status_code in TEXT_REJECTED or "too large" in response.text[:1000]:
                raise TextRejectedError(f"embedding service rejected the text: {response.text}")
            response.raise_for_status()
            data = sorted(response.json()["data"], key=lambda item: item["index"])
            vectors = [[float(x) for x in item["embedding"]] for item in data]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
            raise SemanticSearchError(f"embedding service failed: {error}") from error
        if len(vectors) != len(texts):
            raise SemanticSearchError("embedding service returned the wrong number of vectors")
        return vectors


def embedder(settings: Settings) -> Embedder | None:
    """The configured embedder, or None if semantic search is switched off."""
    if not settings.embedding_url:
        return None
    key = settings.embedding_api_key.get_secret_value() if settings.embedding_api_key else None
    return OpenAIEmbedder(settings.embedding_url, settings.embedding_model, key)


def vector_literal(vector: Sequence[float]) -> str:
    """A vector in pgvector's text format."""
    return "[" + ",".join(repr(float(x)) for x in vector) + "]"


async def vector_available(db: AsyncSession) -> bool:
    """True if the pgvector extension is installed on the database server."""
    query = text("SELECT 1 FROM pg_available_extensions WHERE name = 'vector'")
    return (await db.scalar(query)) is not None


async def table_dimensions(db: AsyncSession) -> int | None:
    """Dimension of the embedding column, or None if the table does not exist."""
    row = await db.scalar(
        text(
            "SELECT atttypmod FROM pg_attribute "
            "WHERE attrelid = to_regclass('page_embeddings') AND attname = 'embedding'"
        )
    )
    return int(row) if row is not None else None


REQUIRED_EMBEDDING_SQL = text(
    "SELECT attnotnull FROM pg_attribute "
    "WHERE attrelid = to_regclass('page_embeddings') AND attname = 'embedding'"
)


async def ensure_schema(db: AsyncSession, embedder: Embedder) -> int:
    """Create the extension and the embedding table for the model; return its dimension.

    A model with another dimension replaces the table; embeddings of another model with the
    same dimension are removed. Either way the worker computes them again.
    """
    if not await vector_available(db):
        raise SemanticSearchError("the PostgreSQL extension pgvector is not installed")
    dimensions = len((await embedder.embed([PROBE]))[0])
    try:
        async with db.begin_nested():
            await db.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    except DBAPIError as error:
        raise SemanticSearchError(
            "cannot create the extension vector; run CREATE EXTENSION vector; "
            "as a database superuser in the Folianto database"
        ) from error
    current = await table_dimensions(db)
    if current is not None and current != dimensions:
        log.warning(
            "embedding dimension changed, recomputing all embeddings",
            extra={"old": current, "new": dimensions, "model": embedder.model},
        )
        await db.execute(text("DROP TABLE page_embeddings"))
        current = None
    if current is None:
        await db.execute(
            text(
                "CREATE TABLE page_embeddings ("
                " document_id integer NOT NULL,"
                " number integer NOT NULL,"
                " model text NOT NULL,"
                f" embedding vector({dimensions}),"  # NULL: the model does not accept the text
                " PRIMARY KEY (document_id, number),"
                " FOREIGN KEY (document_id, number) REFERENCES pages (document_id, number)"
                " ON DELETE CASCADE)"
            )
        )
        await _create_index(db, dimensions)
    elif await db.scalar(REQUIRED_EMBEDDING_SQL):  # created by version 0.13 or older
        await db.execute(text("ALTER TABLE page_embeddings ALTER embedding DROP NOT NULL"))
    removed = await db.execute(
        text("DELETE FROM page_embeddings WHERE model <> :model"), {"model": embedder.model}
    )
    if removed.rowcount:  # type: ignore[attr-defined]
        log.info("embeddings of another model removed", extra={"pages": removed.rowcount})  # type: ignore[attr-defined]
    await db.flush()
    return dimensions


def indexed_expression(dimensions: int) -> tuple[str, str] | None:
    """How to index and compare embeddings: the SQL type and its operator class.

    The index takes up to 2000 dimensions, or 4000 with half the precision, which is plenty for
    ranking. None: no index is possible, and every embedding is compared.
    """
    if dimensions <= MAX_VECTOR_INDEX:
        return f"vector({dimensions})", "vector_cosine_ops"
    if dimensions <= MAX_HALFVEC_INDEX:
        return f"halfvec({dimensions})", "halfvec_cosine_ops"
    return None


async def _create_index(db: AsyncSession, dimensions: int) -> None:
    """Index the embeddings if possible. Search works without the index, only slower."""
    expression = indexed_expression(dimensions)
    if expression is None:
        log.warning("too many dimensions for an index", extra={"dimensions": dimensions})
        return
    kind, operators = expression
    column = "embedding" if kind.startswith("vector") else f"(embedding::{kind})"
    try:
        async with db.begin_nested():
            await db.execute(
                text(
                    "CREATE INDEX ix_page_embeddings_embedding ON page_embeddings "
                    f"USING hnsw ({column} {operators})"
                )
            )
    except DBAPIError:  # halfvec needs pgvector 0.7
        log.warning("cannot index the embeddings", exc_info=True, extra={"dimensions": dimensions})


async def ready(db: AsyncSession) -> bool:
    """True if the embedding table exists."""
    return await table_dimensions(db) is not None


PENDING_PAGES = text(
    """
    SELECT p.number, p.text FROM pages p
    LEFT JOIN page_embeddings e ON e.document_id = p.document_id AND e.number = p.number
    WHERE p.document_id = :document_id AND e.document_id IS NULL AND btrim(p.text) <> ''
    ORDER BY p.number
    """
)


# The text may have been replaced while the embedding was computed. The row stays locked until
# the embedding is stored, so that replacing the page afterwards removes the embedding too.
STORE_EMBEDDING = text(
    """
    INSERT INTO page_embeddings (document_id, number, model, embedding)
    SELECT p.document_id, p.number, :model, CAST(:embedding AS vector) FROM pages p
    WHERE p.document_id = :document_id AND p.number = :number AND p.text = :text
    FOR KEY SHARE
    ON CONFLICT DO NOTHING
    """
)


async def embed_document(document_id: int, embedder: Embedder, max_chars: int) -> int:
    """Compute the missing embeddings of a document's pages. Returns how many pages were done.

    Every batch is stored on its own: a large document takes long, and a failure or restart
    must not throw away what is finished. No transaction is open while the service computes.
    """
    async with session_scope() as db:
        pages = (await db.execute(PENDING_PAGES, {"document_id": document_id})).all()
    for start in range(0, len(pages), BATCH_SIZE):
        batch = pages[start : start + BATCH_SIZE]
        vectors = await _embed_pages(embedder, [row.text[:max_chars] for row in batch])
        async with session_scope() as db:
            await db.execute(
                STORE_EMBEDDING,
                [
                    {
                        "document_id": document_id,
                        "number": row.number,
                        "text": row.text,
                        "model": embedder.model,
                        "embedding": vector_literal(vector) if vector is not None else None,
                    }
                    for row, vector in zip(batch, vectors, strict=True)
                ],
            )
        skipped = [row.number for row, vector in zip(batch, vectors, strict=True) if vector is None]
        if skipped:
            log.warning(
                "the embedding service does not accept the text of these pages",
                extra={"document": document_id, "pages": skipped},
            )
    if pages:
        log.info("document embedded", extra={"document": document_id, "pages": len(pages)})
    return len(pages)


async def _embed_pages(embedder: Embedder, texts: list[str]) -> list[list[float] | None]:
    """One vector per text; None for a text the service does not accept at any length."""
    try:
        return list(await embedder.embed(texts))
    except TextRejectedError:
        log.info("embedding service rejected a batch, trying the pages one by one", exc_info=True)
    vectors = [await _embed_shortened(embedder, value) for value in texts]
    if all(vector is None for vector in vectors):
        await embedder.embed([PROBE])  # raises if the service rejects everything
    return vectors


async def _embed_shortened(embedder: Embedder, value: str) -> list[float] | None:
    """Embed a text, or as much of its beginning as the model takes: tables and numbers have
    many more tokens per character than prose."""
    while value:
        try:
            [vector] = await embedder.embed([value])
        except TextRejectedError:
            value = value[: len(value) // 2] if len(value) > MIN_CHARS else ""
        else:
            return vector
    return None


async def pending_document_ids(db: AsyncSession, limit: int = 1000) -> list[int]:
    """Indexed documents with pages that have text but no embedding yet."""
    rows = await db.scalars(
        text(
            """
            SELECT DISTINCT p.document_id FROM pages p
            LEFT JOIN page_embeddings e ON e.document_id = p.document_id AND e.number = p.number
            WHERE e.document_id IS NULL AND btrim(p.text) <> ''
            ORDER BY p.document_id LIMIT :limit
            """
        ),
        {"limit": limit},
    )
    return list(rows.all())


_FILTER = """
      f.library_id = ANY(:library_ids)
      AND (CAST(:document_id AS integer) IS NULL OR d.id = CAST(:document_id AS integer))
      AND (CAST(:language AS text) IS NULL OR d.language = CAST(:language AS text))
"""

# How many pages a search would have to compare, and whether there is an index.
SEARCHED_PAGES_SQL = text(
    f"""
    SELECT coalesce(sum(d.page_count), 0) AS pages,
           to_regclass('ix_page_embeddings_embedding') IS NOT NULL AS indexed
    FROM documents d JOIN library_folders f ON f.id = d.folder_id
    WHERE {_FILTER}
    """  # noqa: S608 - a constant
)

EXACT_SQL = f"""
    SELECT e.document_id, e.number, 1 - (e.embedding <=> CAST(:query AS vector)) AS similarity,
           left(p.text, :snippet_chars) AS snippet
    FROM page_embeddings e
    JOIN pages p ON p.document_id = e.document_id AND p.number = e.number
    JOIN documents d ON d.id = e.document_id
    JOIN library_folders f ON f.id = d.folder_id
    WHERE {_FILTER} AND e.embedding IS NOT NULL
    ORDER BY e.embedding <=> CAST(:query AS vector), e.document_id, e.number
    LIMIT :limit
"""  # noqa: S608 - a constant

# The index only answers "the nearest n of all pages", in exactly this form: no filter, no
# second sort column. The filter therefore applies to those candidates afterwards.
NEAREST_SQL = """
    WITH nearest AS MATERIALIZED (
        SELECT document_id, number, {distance} AS distance
        FROM page_embeddings ORDER BY {distance} LIMIT :candidates
    )
    SELECT n.document_id, n.number, 1 - n.distance AS similarity,
           left(p.text, :snippet_chars) AS snippet
    FROM nearest n
    JOIN pages p ON p.document_id = n.document_id AND p.number = n.number
    JOIN documents d ON d.id = n.document_id
    JOIN library_folders f ON f.id = d.folder_id
    WHERE {filter} AND n.distance IS NOT NULL
    ORDER BY n.distance, n.document_id, n.number
    LIMIT :limit
"""


@dataclass(frozen=True)
class SimilarPage:
    document_id: int
    page: int
    similarity: float
    snippet: str


def shorten(value: str, length: int = SNIPPET_LENGTH) -> str:
    """The text on one line, cut at a word boundary."""
    flat = " ".join(value.split())
    if len(flat) <= length:
        return flat
    return flat[:length].rsplit(" ", 1)[0] + " …"


async def similar_pages(
    db: AsyncSession,
    vector: Sequence[float],
    library_ids: list[int],
    *,
    limit: int,
    document_id: int | None = None,
    language: str | None = None,
) -> list[SimilarPage]:
    """Pages closest in meaning to ``vector``, most similar first.

    A few thousand pages are compared one by one. Larger collections use the index, which
    finds the nearest pages of all libraries: if too few of them may be shown (the user can
    read only some libraries), all readable pages are compared after all.
    """
    parameters = {
        "query": vector_literal(vector),
        "library_ids": library_ids,
        "document_id": document_id,
        "language": language,
        "limit": limit,
        "snippet_chars": SNIPPET_LENGTH * 2,
    }
    rows: Sequence[Row[Any]] = []
    expression = indexed_expression(len(vector))
    candidates = min(max(4 * limit, MIN_CANDIDATES), MAX_CANDIDATES)
    if expression is not None and limit <= candidates:
        filters = {key: parameters[key] for key in ("library_ids", "document_id", "language")}
        searched = (await db.execute(SEARCHED_PAGES_SQL, filters)).one()
        if searched.indexed and searched.pages > EXACT_PAGES:
            rows = await _nearest(db, expression[0], candidates, parameters)
    if len(rows) < limit:
        rows = (await db.execute(text(EXACT_SQL), parameters)).all()
    return [
        SimilarPage(
            document_id=row.document_id,
            page=row.number,
            similarity=float(row.similarity),
            snippet=shorten(row.snippet),
        )
        for row in rows
    ]


async def _nearest(
    db: AsyncSession, kind: str, candidates: int, parameters: dict[str, Any]
) -> Sequence[Row[Any]]:
    # The index looks at this many pages; it never returns more.
    await db.execute(
        text("SELECT set_config('hnsw.ef_search', :value, true)"), {"value": str(candidates)}
    )
    column = "embedding" if kind.startswith("vector") else f"embedding::{kind}"
    distance = f"{column} <=> CAST(:query AS {kind})"
    sql = NEAREST_SQL.format(distance=distance, filter=_FILTER)
    return (await db.execute(text(sql), {**parameters, "candidates": candidates})).all()
