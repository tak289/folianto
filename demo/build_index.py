"""Finish the demo's PDFs and index them with Folianto's own code.

    uv run --project ../backend --group demo python build_index.py RENDERED TARGET

RENDERED is the output folder of ``render.js``. TARGET gets what the demo loads: the documents,
their thumbnails and ``content.sqlite.gz``.
"""

import argparse
import gzip
import hashlib
import json
import logging
import re
import shutil
import sqlite3
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import pymupdf
import snowballstemmer  # type: ignore[import-untyped]

from folianto.language import detect_language, search_config
from folianto.pdf import ExtractedDocument, PdfError, extract, recognise_pages, render_thumbnail
from folianto.titles import display_title

log = logging.getLogger("demo")

HERE = Path(__file__).parent
DISK = "/srv/documents"
# The same date for all files, so that the same texts always give the same demo.
MODIFIED = "2026-12-24T10:00:00Z"
PDF_DATE = "D:20261224100000Z"
DAMAGED = "special/damaged-file.pdf"
WORD = re.compile(r"[^\W\d_]{3,}")
A4 = pymupdf.paper_rect("a4")


def millimetres(value: float) -> float:
    return value * 72 / 25.4


def add_fields(pdf: pymupdf.Document, fields: list[list[Any]]) -> None:
    """Add form fields to the first page: name, kind, label and box in millimetres."""
    for name, kind, label, x, y, width, height in fields:
        widget = pymupdf.Widget()
        widget.field_name = name
        widget.field_label = label
        widget.rect = pymupdf.Rect(*map(millimetres, (x, y, x + width, y + height)))
        if kind == "check":
            widget.field_type = pymupdf.PDF_WIDGET_TYPE_CHECKBOX
            widget.field_value = False
        else:
            widget.field_type = pymupdf.PDF_WIDGET_TYPE_TEXT
            widget.text_fontsize = 11
            if kind == "area":
                widget.field_flags = pymupdf.PDF_TX_FIELD_IS_MULTILINE
        pdf[0].add_widget(widget)


def finish(rendered: Path, document: dict[str, Any], target: Path) -> None:
    """Write the final PDF: with metadata and form fields, or made from the picture of a scan."""
    source = rendered / document["path"]
    picture = source.with_name(source.name + ".png")
    if picture.exists():
        pdf = pymupdf.open()
        pixmap = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.Pixmap(picture))
        image = pixmap.tobytes("jpeg", jpg_quality=60)
        pdf.new_page(width=A4.width, height=A4.height).insert_image(A4, stream=image)
    else:
        pdf = pymupdf.open(source)
    add_fields(pdf, document.get("form") or [])
    pdf.set_metadata(
        {
            "title": document["title"] or "",
            "author": document["author"] or "",
            "creationDate": PDF_DATE,
            "modDate": PDF_DATE,
        }
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    pdf.save(target, garbage=3, deflate=True, no_new_id=True)


def word_forms(texts: Iterable[tuple[str | None, str]]) -> list[tuple[str, str, str]]:
    """(word, language, stem) for the words that occur in more than one form."""
    forms: dict[tuple[str, str], set[str]] = {}
    for language, text in texts:
        config = search_config(language)
        if language is None or config not in snowballstemmer.algorithms():
            continue
        stemmer = snowballstemmer.stemmer(config)
        for word in {word.lower() for word in WORD.findall(text)}:
            forms.setdefault((language, stemmer.stemWord(word)), set()).add(word)
    return sorted(
        (word, language, stem)
        for (language, stem), words in forms.items()
        if len(words) > 1
        for word in words
    )


def index(db: sqlite3.Connection, path: str, file: Path, thumbnails: Path) -> None:
    """Add a file to the database as Folianto's worker would do it."""
    row: dict[str, Any] = {
        "path": f"{DISK}/{path}",
        "size": file.stat().st_size,
        "modified": MODIFIED,
        "status": "indexed",
        "title": display_title(None, path),
    }
    pages: list[str] = []
    try:
        extracted = extract(file)
        row |= {"metadata_title": extracted.title, "author": extracted.author}
        if extracted.needs_ocr and shutil.which("tesseract"):
            extracted = ExtractedDocument(
                pages=recognise_pages(file, "deu+eng", 300),
                title=extracted.title,
                author=extracted.author,
            )
            row["text_source"] = "ocr"
        pages = extracted.pages
        row |= {
            "title": display_title(extracted.title, path),
            "page_count": extracted.page_count,
            "language": detect_language("\n".join(pages)),
            "needs_ocr": extracted.needs_ocr,
        }
    except PdfError as error:
        message = str(error).replace(str(file), row["path"])
        row |= {"status": "failed", "error": message}
    columns = ", ".join(row)
    values = ", ".join(f":{column}" for column in row)
    file_id = db.execute(f"INSERT INTO files ({columns}) VALUES ({values})", row).lastrowid  # noqa: S608
    db.executemany(
        "INSERT INTO pages (file_id, number, text) VALUES (?, ?, ?)",
        [(file_id, number, text) for number, text in enumerate(pages, start=1)],
    )
    if row["status"] == "indexed":
        (thumbnails / f"{file_id}.jpg").write_bytes(render_thumbnail(file).image)
    log.info("%s: %s", path, row.get("error") or f"{len(pages)} pages, {row['language']}")


def build(rendered: Path, target: Path) -> None:
    """Make everything the demo loads."""
    documents = json.loads((rendered / "documents.json").read_text())
    shutil.rmtree(target, ignore_errors=True)
    thumbnails = target / "thumbnails"
    thumbnails.mkdir(parents=True)
    files = target / "documents"
    for document in documents:
        finish(rendered / "pdf", document, files / document["path"])
    damaged = files / DAMAGED
    damaged.parent.mkdir(parents=True, exist_ok=True)
    damaged.write_bytes(b"This file was damaged while it was copied.\n" * 20)

    database = target / "content.sqlite"
    db = sqlite3.connect(database)
    db.executescript((HERE / "content.sql").read_text())
    for path in sorted(str(file.relative_to(files)) for file in files.rglob("*.pdf")):
        index(db, path, files / path, thumbnails)
    db.execute("INSERT INTO pages_fts (pages_fts) VALUES ('rebuild')")
    db.execute("INSERT INTO pages_fts (pages_fts) VALUES ('optimize')")
    texts = db.execute("SELECT f.language, p.text FROM pages p JOIN files f ON f.id = p.file_id")
    db.executemany("INSERT INTO word_forms VALUES (?, ?, ?)", word_forms(texts.fetchall()))
    db.commit()
    db.execute("VACUUM")
    db.close()
    content = database.read_bytes()
    (target / "content.sqlite.gz").write_bytes(gzip.compress(content, mtime=0))
    database.unlink()
    version = hashlib.sha256(content).hexdigest()[:12]
    (target / "version.json").write_text(json.dumps({"version": version}))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rendered", type=Path)
    parser.add_argument("target", type=Path)
    arguments = parser.parse_args()
    build(arguments.rendered.resolve(), arguments.target.resolve())
