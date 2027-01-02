from pathlib import Path

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from folianto import libraries
from folianto.indexing import index_document
from folianto.models import Document
from folianto.scanner import scan_folder
from folianto.search import HIGHLIGHT_END, HIGHLIGHT_START, search_pages, search_sql, tidy_snippet
from tests.helpers import ENGLISH, GERMAN, make_pdf


async def indexed_library(db: AsyncSession, folder: Path) -> int:
    make_pdf(folder / "washer.pdf", ["Inhalt", GERMAN])
    make_pdf(folder / "coffee.pdf", [ENGLISH])
    library = await libraries.save_library(
        db, None, name="L", description="", folders=[str(folder)], group_ids=[]
    )
    await scan_folder(db, library.folders[0])
    for document in await db.scalars(select(Document)):
        await index_document(db, document)
    return library.id


async def test_finds_stemmed_words_with_highlighted_snippet(
    db: AsyncSession, tmp_path: Path
) -> None:
    library_id = await indexed_library(db, tmp_path)
    [hit] = await search_pages(db, "Waschmaschinen", [library_id])
    assert hit.page == 2
    assert f"{HIGHLIGHT_START}Waschmaschine{HIGHLIGHT_END}" in hit.snippet
    assert hit.rank > 0


async def test_finds_model_numbers_and_english(db: AsyncSession, tmp_path: Path) -> None:
    library_id = await indexed_library(db, tmp_path)
    assert len(await search_pages(db, "WTX-4711", [library_id])) == 1
    assert len(await search_pages(db, "descaling boiler", [library_id])) == 1
    assert len(await search_pages(db, '"coffee machine" -tea', [library_id])) == 1


async def test_respects_libraries_and_empty_queries(db: AsyncSession, tmp_path: Path) -> None:
    library_id = await indexed_library(db, tmp_path)
    assert await search_pages(db, "Waschmaschine", []) == []
    assert await search_pages(db, "Waschmaschine", [library_id + 1]) == []
    assert await search_pages(db, "   ", [library_id]) == []
    assert await search_pages(db, "Waschmaschine", [library_id], offset=1) == []


async def test_finds_words_in_documents_of_unknown_language(
    db: AsyncSession, tmp_path: Path
) -> None:
    make_pdf(tmp_path / "short.pdf", ["Serial 0815"])
    library_id = await indexed_library(db, tmp_path)
    assert len(await search_pages(db, "serial", [library_id])) == 1


async def test_search_uses_the_indexes(db: AsyncSession, tmp_path: Path) -> None:
    library_id = await indexed_library(db, tmp_path)
    sql, parameters = search_sql(["english", "german"])
    # The planner needs a table of some size, and statistics about it, to choose an index.
    await db.execute(
        text(
            "INSERT INTO pages (document_id, number, text, tsv, simple_tsv)"
            " SELECT (SELECT min(id) FROM documents), number, 'filler',"
            " to_tsvector('english', 'filler'), to_tsvector('simple', 'filler')"
            " FROM generate_series(100, 5000) AS number"
        )
    )
    await db.execute(text("ANALYZE pages, documents"))
    plan = "\n".join(
        await db.scalars(
            text(f"EXPLAIN {sql}"),
            {
                **parameters,
                "query": "Waschmaschine",
                "library_ids": [library_id],
                "headline_options": "",
                "limit": 10,
                "offset": 0,
                "document_id": None,
                "language": None,
            },
        )
    )
    assert plan.count("Bitmap Index Scan on ix_pages_tsv") == 2
    assert plan.count("Bitmap Index Scan on ix_pages_simple_tsv") == 1


def test_tidy_snippet() -> None:
    assert tidy_snippet("Akku\n laden ........ 12\n\nEnde") == "Akku laden … 12 Ende"
    assert tidy_snippet("Mo-Fr") == "Mo-Fr"
