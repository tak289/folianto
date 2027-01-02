"""Search over the extracted page text: full-text, semantic (by meaning) and both combined."""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import semantic
from folianto.logs import untrusted
from folianto.semantic import Embedder, NotConfiguredError, SemanticSearchError

log = logging.getLogger(__name__)

# Markers around highlighted words in snippets. Control characters cannot occur in the
# extracted text, so clients can escape the snippet and then turn the markers into markup.
HIGHLIGHT_START = "\x02"
HIGHLIGHT_END = "\x03"

_LEADERS = re.compile(r"(?:\s*[.·…_-]){4,}")


def tidy_snippet(snippet: str) -> str:
    """Put a snippet on one line and shorten dot leaders (tables of contents)."""
    return " ".join(_LEADERS.sub(" … ", snippet).split())


# Pages match if the query matches in the document's language configuration or, for words the
# language-specific stemming does not handle (names, model numbers), in the "simple" one. Each
# configuration is searched on its own: PostgreSQL can only use the indexes when the query does
# not depend on the page.
SEARCH_CONFIGS_SQL = text(
    """
    SELECT DISTINCT d.search_config
    FROM documents d
    JOIN library_folders f ON f.id = d.folder_id
    WHERE f.library_id = ANY(:library_ids) AND d.search_config <> 'simple'
    ORDER BY d.search_config
    """
)

_MATCHES_IN_CONFIG = """
        UNION
        SELECT p.document_id, p.number
        FROM pages p
        JOIN documents d ON d.id = p.document_id
        WHERE p.tsv @@ websearch_to_tsquery(
                  CAST(CAST(:config_{number} AS text) AS regconfig), :query)
          AND d.search_config = CAST(:config_{number} AS text)
"""

_SEARCH_SQL = """
    WITH matches AS (
        SELECT p.document_id, p.number
        FROM pages p
        WHERE p.simple_tsv @@ websearch_to_tsquery('simple', :query)
        {configs}
    ), hits AS (
        SELECT p.document_id, p.number, d.search_config,
               ts_rank_cd(p.tsv, websearch_to_tsquery(CAST(d.search_config AS regconfig), :query))
               + ts_rank_cd(p.simple_tsv, websearch_to_tsquery('simple', :query)) AS rank
        FROM matches
        JOIN pages p ON p.document_id = matches.document_id AND p.number = matches.number
        JOIN documents d ON d.id = p.document_id
        JOIN library_folders f ON f.id = d.folder_id
        WHERE f.library_id = ANY(:library_ids)
          AND (CAST(:document_id AS integer) IS NULL OR d.id = CAST(:document_id AS integer))
          AND (CAST(:language AS text) IS NULL OR d.language = CAST(:language AS text))
        ORDER BY rank DESC, p.document_id, p.number
        LIMIT :limit OFFSET :offset
    )
    SELECT document_id, number, rank FROM hits ORDER BY rank DESC, document_id, number
"""

# Making snippets is slow (the text of the page is parsed again), so it is done only for the
# pages that are shown.
SNIPPETS_SQL = text(
    """
    SELECT p.document_id, p.number,
           ts_headline(CAST(d.search_config AS regconfig), p.text,
                       websearch_to_tsquery(CAST(d.search_config AS regconfig), :query)
                       || websearch_to_tsquery('simple', :query),
                       :headline_options) AS snippet
    FROM unnest(CAST(:document_ids AS integer[]), CAST(:numbers AS integer[]))
         AS shown (document_id, number)
    JOIN pages p ON p.document_id = shown.document_id AND p.number = shown.number
    JOIN documents d ON d.id = p.document_id
    """
)


def search_sql(configs: Sequence[str]) -> tuple[str, dict[str, str]]:
    """The search statement for documents with these configurations, and its parameters."""
    matches = "".join(_MATCHES_IN_CONFIG.format(number=n) for n in range(len(configs)))
    parameters = {f"config_{number}": config for number, config in enumerate(configs)}
    return _SEARCH_SQL.format(configs=matches), parameters


HEADLINE_OPTIONS = (
    f"StartSel={HIGHLIGHT_START}, StopSel={HIGHLIGHT_END}, "
    'MaxWords=35, MinWords=15, MaxFragments=2, FragmentDelimiter=" … "'
)


@dataclass(frozen=True)
class PageHit:
    document_id: int
    page: int
    rank: float
    snippet: str
    # How the page was found: "text" (its words), "semantic" (its meaning) or "both".
    match: str = "text"


class SearchMode(StrEnum):
    TEXT = "text"
    SEMANTIC = "semantic"
    HYBRID = "hybrid"


# Reciprocal rank fusion: score = sum of 1 / (RRF_K + rank) over the full-text and semantic
# rankings. Each ranking contributes its best POOL pages, no matter which part of the result is
# asked for: with a pool that grows from page to page, the order would change in between, and
# hits would appear twice or never. Searches by words alone have no such limit.
RRF_K = 60
POOL = 200


async def search_pages(
    db: AsyncSession,
    query: str,
    library_ids: list[int],
    *,
    limit: int = 50,
    offset: int = 0,
    document_id: int | None = None,
    language: str | None = None,
) -> list[PageHit]:
    """Return the best-matching pages in the given libraries, best first.

    ``document_id`` restricts the search to one document, ``language`` (ISO 639-1 code) to
    documents in that language.
    """
    hits = await _ranked_pages(
        db,
        query,
        library_ids,
        limit=limit,
        offset=offset,
        document_id=document_id,
        language=language,
    )
    log.debug(
        "search", extra={"query": untrusted(query), "hits": len(hits), "libraries": library_ids}
    )
    return await _with_snippets(db, query, hits)


async def _ranked_pages(
    db: AsyncSession,
    query: str,
    library_ids: list[int],
    *,
    limit: int,
    offset: int = 0,
    document_id: int | None = None,
    language: str | None = None,
) -> list[PageHit]:
    """Like :func:`search_pages`, without the snippets."""
    if not query.strip() or not library_ids:
        return []
    configs = (await db.scalars(SEARCH_CONFIGS_SQL, {"library_ids": library_ids})).all()
    sql, config_parameters = search_sql(configs)
    rows = await db.execute(
        text(sql),
        {
            **config_parameters,
            "query": query,
            "library_ids": library_ids,
            "limit": limit,
            "offset": offset,
            "document_id": document_id,
            "language": language,
        },
    )
    return [PageHit(row.document_id, row.number, float(row.rank), snippet="") for row in rows]


async def _with_snippets(db: AsyncSession, query: str, hits: list[PageHit]) -> list[PageHit]:
    """Add the text around the matched words to the hits that were found by their words."""
    textual = [hit for hit in hits if hit.match != "semantic"]
    if not textual:
        return hits
    rows = await db.execute(
        SNIPPETS_SQL,
        {
            "query": query,
            "headline_options": HEADLINE_OPTIONS,
            "document_ids": [hit.document_id for hit in textual],
            "numbers": [hit.page for hit in textual],
        },
    )
    snippets = {(row.document_id, row.number): tidy_snippet(row.snippet) for row in rows}
    return [
        replace(hit, snippet=snippets.get((hit.document_id, hit.page), hit.snippet)) for hit in hits
    ]


def fuse(textual: list[PageHit], similar: list[semantic.SimilarPage]) -> list[PageHit]:
    """Combine the full-text and semantic rankings by reciprocal rank fusion."""
    scores: dict[tuple[int, int], float] = {}
    hits: dict[tuple[int, int], PageHit] = {}
    for rank, hit in enumerate(textual, start=1):
        key = (hit.document_id, hit.page)
        scores[key] = 1 / (RRF_K + rank)
        hits[key] = hit
    for rank, page in enumerate(similar, start=1):
        key = (page.document_id, page.page)
        scores[key] = scores.get(key, 0.0) + 1 / (RRF_K + rank)
        if key in hits:
            hits[key] = replace(hits[key], match="both")
        else:
            hits[key] = PageHit(page.document_id, page.page, 0.0, page.snippet, "semantic")
    ordered = sorted(scores, key=lambda key: (-scores[key], key))
    return [replace(hits[key], rank=scores[key]) for key in ordered]


async def find_pages(
    db: AsyncSession,
    query: str,
    library_ids: list[int],
    *,
    mode: SearchMode | None = None,
    embedder: Embedder | None = None,
    limit: int = 50,
    offset: int = 0,
    document_id: int | None = None,
    language: str | None = None,
) -> list[PageHit]:
    """Search pages by their words, their meaning, or both (``mode``), best first.

    Without a mode, both are combined when semantic search is configured (``embedder``) and
    full-text search is used otherwise. Raises SemanticSearchError if a semantic mode is
    requested but not available; a hybrid search falls back to full text if the embedding
    service fails. Modes with semantic search end after the best ``POOL`` pages of each ranking.
    """
    available = embedder is not None and await semantic.ready(db)
    if mode is None:
        mode = SearchMode.HYBRID if available else SearchMode.TEXT
    if mode is SearchMode.TEXT:
        return await search_pages(
            db,
            query,
            library_ids,
            limit=limit,
            offset=offset,
            document_id=document_id,
            language=language,
        )
    if not available or embedder is None:
        raise NotConfiguredError("semantic search is not configured")
    if not query.strip() or not library_ids:
        return []
    try:
        [vector] = await embedder.embed([query])
    except SemanticSearchError:
        if mode is SearchMode.SEMANTIC:
            raise
        log.warning("embedding the query failed, using full-text search", exc_info=True)
        return await search_pages(
            db,
            query,
            library_ids,
            limit=limit,
            offset=offset,
            document_id=document_id,
            language=language,
        )
    if mode is SearchMode.SEMANTIC:
        similar = await semantic.similar_pages(
            db, vector, library_ids, limit=POOL, document_id=document_id, language=language
        )
        return [
            PageHit(p.document_id, p.page, p.similarity, p.snippet, "semantic")
            for p in similar[offset : offset + limit]
        ]
    textual = await _ranked_pages(
        db, query, library_ids, limit=POOL, document_id=document_id, language=language
    )
    similar = await semantic.similar_pages(
        db, vector, library_ids, limit=POOL, document_id=document_id, language=language
    )
    hits = fuse(textual, similar)[offset : offset + limit]
    log.debug("hybrid search", extra={"query": untrusted(query), "hits": len(hits)})
    return await _with_snippets(db, query, hits)
