import hashlib
from pathlib import Path

from folianto.pdf import clean_text, extract, sha256
from folianto.pdf_reader import page_count
from tests.helpers import ENGLISH, GERMAN, make_pdf


def test_page_count(tmp_path: Path) -> None:
    assert page_count(make_pdf(tmp_path / "a.pdf", ["one", "two", "three"])) == 3


def test_extract_text_and_metadata(tmp_path: Path) -> None:
    path = make_pdf(tmp_path / "a.pdf", [GERMAN, ENGLISH], title="Handbuch", author="ACME")
    before = path.read_bytes()
    extracted = extract(path)
    assert extracted.page_count == 2
    assert "Waschmaschine" in extracted.pages[0]
    assert "coffee machine" in extracted.pages[1]
    assert (extracted.title, extracted.author) == ("Handbuch", "ACME")
    assert not extracted.needs_ocr
    assert path.read_bytes() == before


def test_document_without_text_needs_ocr(tmp_path: Path) -> None:
    extracted = extract(make_pdf(tmp_path / "scan.pdf", ["", ""]))
    assert extracted.needs_ocr
    assert extracted.title is None


def test_empty_list_of_pages_does_not_need_ocr() -> None:
    from folianto.pdf import ExtractedDocument

    assert not ExtractedDocument(pages=[], title=None, author=None).needs_ocr


def test_clean_text_removes_control_characters() -> None:
    assert clean_text("a\x00b\x02c\x03d\te\nf") == "abcd\te\nf"
    assert clean_text("half a \ud83d character") == "half a ? character"


def test_sha256(tmp_path: Path) -> None:
    path = tmp_path / "file.bin"
    path.write_bytes(b"x" * 3000)
    assert sha256(path, chunk_size=1024) == hashlib.sha256(b"x" * 3000).hexdigest()


def test_render_thumbnail(tmp_path: Path) -> None:
    import pymupdf

    from folianto.pdf import render_thumbnail

    path = make_pdf(tmp_path / "a.pdf", [GERMAN, ENGLISH])
    thumbnail = render_thumbnail(path, width=200)
    assert thumbnail.image[:2] == b"\xff\xd8"  # JPEG
    assert thumbnail.width == 200
    assert thumbnail.height == 284  # A4 portrait
    pixmap = pymupdf.Pixmap(thumbnail.image)
    assert (pixmap.width, pixmap.height) == (200, 284)


def test_render_thumbnail_of_empty_document(tmp_path: Path) -> None:
    import pymupdf
    import pytest

    from folianto.pdf import render_thumbnail

    path = tmp_path / "empty.pdf"
    path.write_bytes(b"%PDF-1.7\n")
    with pytest.raises((ValueError, pymupdf.FileDataError, RuntimeError)):
        render_thumbnail(path)
