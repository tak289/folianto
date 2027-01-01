"""Tests of build_index.py: uv run --project ../backend --group demo pytest -c /dev/null ."""

import gzip
import json
import shutil
import sqlite3
from pathlib import Path

import pymupdf
import pytest
from build_index import add_fields, build, finish, word_forms


def make_pdf(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pdf = pymupdf.open()
    pdf.new_page().insert_textbox(pymupdf.Rect(50, 50, 500, 700), text)
    pdf.save(path)


def document(path: str, **more: object) -> dict[str, object]:
    return {"path": path, "title": None, "author": None, **more}


def test_word_forms_by_language() -> None:
    forms = word_forms(
        [("en", "Houses and a house"), ("de", "Haus, Häuser"), (None, "x"), ("ja", "y")]
    )
    assert ("house", "en", "hous") in forms
    assert ("houses", "en", "hous") in forms
    assert {word for word, language, _ in forms if language == "de"} == {"haus", "häuser"}
    assert not any(word == "and" for word, _, _ in forms)


def test_add_fields() -> None:
    pdf = pymupdf.open()
    pdf.new_page()
    add_fields(
        pdf,
        [
            ["name", "text", "Name", 25, 77, 160, 9],
            ["ok", "check", "OK", 25, 100, 6, 6],
            ["more", "area", "More", 25, 120, 160, 30],
        ],
    )
    fields = {widget.field_name: widget for widget in pdf[0].widgets()}
    assert {name: widget.field_type_string for name, widget in fields.items()} == {
        "name": "Text",
        "ok": "CheckBox",
        "more": "Text",
    }


def test_finish_sets_metadata_and_is_reproducible(tmp_path: Path) -> None:
    make_pdf(tmp_path / "a.pdf", "text")
    for target in ("1.pdf", "2.pdf"):
        finish(tmp_path, document("a.pdf", title="A", author="B"), tmp_path / target)
    assert (tmp_path / "1.pdf").read_bytes() == (tmp_path / "2.pdf").read_bytes()
    metadata = pymupdf.open(tmp_path / "1.pdf").metadata
    assert metadata is not None
    assert (metadata["title"], metadata["author"]) == ("A", "B")


def test_finish_makes_a_pdf_without_text_from_a_picture(tmp_path: Path) -> None:
    pymupdf.Pixmap(pymupdf.csRGB, pymupdf.IRect(0, 0, 60, 80)).save(tmp_path / "scan.pdf.png")
    finish(tmp_path, document("scan.pdf"), tmp_path / "out" / "scan.pdf")
    page = pymupdf.open(tmp_path / "out" / "scan.pdf")[0]
    assert page.get_text() == ""
    assert len(page.get_images()) == 1


def test_build(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(shutil, "which", lambda _: None)
    text = "The houses of the old town were built a long time ago. Every house has a garden. " * 3
    make_pdf(tmp_path / "pdf" / "history" / "old_town.pdf", text)
    (tmp_path / "documents.json").write_text(json.dumps([document("history/old_town.pdf")]))
    target = tmp_path / "data"
    build(tmp_path, target)

    database = tmp_path / "content.sqlite"
    database.write_bytes(gzip.decompress((target / "content.sqlite.gz").read_bytes()))
    db = sqlite3.connect(database)
    files = db.execute(
        "SELECT path, title, status, page_count, language, error FROM files"
    ).fetchall()
    assert files[0] == ("/srv/documents/history/old_town.pdf", "old town", "indexed", 1, "en", None)
    path, _, status, *_, error = files[1]
    assert (path, status) == ("/srv/documents/special/damaged-file.pdf", "failed")
    assert str(tmp_path) not in error
    assert db.execute(
        "SELECT count(*) FROM pages_fts WHERE pages_fts MATCH 'garden'"
    ).fetchone() == (1,)
    assert ("houses",) in db.execute("SELECT word FROM word_forms").fetchall()
    assert [file.name for file in (target / "thumbnails").iterdir()] == ["1.jpg"]
    version = json.loads((target / "version.json").read_text())["version"]
    build(tmp_path, target)
    assert json.loads((target / "version.json").read_text())["version"] == version
