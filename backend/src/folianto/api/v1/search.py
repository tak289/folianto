"""Search: full-text, semantic, or both combined."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status

from folianto import libraries, search, semantic
from folianto.api.v1.deps import CurrentUser, Db
from folianto.api.v1.documents import documents_out
from folianto.api.v1.schemas import SearchHit, SearchResult, problems
from folianto.config import get_settings

router = APIRouter(tags=["search"])


@router.get("/search", responses=problems(400, 503))
async def search_documents(
    user: CurrentUser,
    db: Db,
    q: Annotated[
        str,
        Query(
            min_length=1,
            max_length=500,
            description='Search terms; supports "phrases", OR and -exclusion.',
        ),
    ],
    library_id: int | None = None,
    mode: Annotated[
        search.SearchMode | None,
        Query(
            description="text: by words; semantic: by meaning; hybrid: both combined. "
            "Default: hybrid if semantic search is configured, otherwise text."
        ),
    ] = None,
    language: Annotated[
        str | None,
        Query(pattern="^[a-z]{2}$", description="Only documents in this language (e.g. de)."),
    ] = None,
    offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> SearchResult:
    """Pages matching the query in the libraries the user may read, best first."""
    ids = await libraries.readable_library_ids(db, user)
    if library_id is not None:
        ids = [i for i in ids if i == library_id]
    try:
        hits = await search.find_pages(
            db,
            q,
            ids,
            mode=mode,
            embedder=semantic.embedder(get_settings()),
            limit=limit,
            offset=offset,
            language=language,
        )
    except semantic.NotConfiguredError as error:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(error)) from error
    except semantic.SemanticSearchError as error:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "the embedding service is not available"
        ) from error
    documents = await documents_out(db, sorted({hit.document_id for hit in hits}))
    return SearchResult(
        query=q,
        hits=[
            SearchHit(
                document=documents[h.document_id],
                page=h.page,
                rank=h.rank,
                snippet=h.snippet,
                match=h.match,
            )
            for h in hits
        ],
    )
