"""Reading PDF files with MuPDF.

These functions parse files that may be broken or made to do harm, so the application does not
call them itself: :mod:`folianto.pdf` runs them in a separate process with limits.
"""

from dataclasses import dataclass
from pathlib import Path

import pymupdf

# Below this many characters per page on average, a document is treated as a scan without a
# usable text layer.
MIN_CHARS_PER_PAGE = 25


@dataclass(frozen=True)
class ExtractedDocument:
    pages: list[str]
    title: str | None
    author: str | None

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def needs_ocr(self) -> bool:
        """True if the document has (almost) no text layer, as with unprocessed scans."""
        if not self.pages:
            return False
        characters = sum(len(page.strip()) for page in self.pages)
        return characters / len(self.pages) < MIN_CHARS_PER_PAGE


def page_count(path: Path) -> int:
    """Return the number of pages of the PDF at ``path``."""
    with pymupdf.open(path) as document:
        return int(document.page_count)


# Control characters except tab, line feed and carriage return. NUL cannot be stored in
# PostgreSQL; the others are reserved for the search highlight markers.
_CONTROL_CHARACTERS = dict.fromkeys([*range(0x09), 0x0B, 0x0C, *range(0x0E, 0x20), 0x7F])


def clean_text(text: str) -> str:
    """Remove what must not reach the database: control characters and broken Unicode, which
    damaged fonts can produce."""
    return text.translate(_CONTROL_CHARACTERS).encode(errors="replace").decode()


def extract(path: Path) -> ExtractedDocument:
    """Extract the text of every page and the title and author metadata."""
    with pymupdf.open(path) as document:
        pages = [clean_text(page.get_text("text")) for page in document]
        metadata = document.metadata or {}
    return ExtractedDocument(
        pages=pages,
        title=clean_text(metadata.get("title") or "").strip() or None,
        author=clean_text(metadata.get("author") or "").strip() or None,
    )


@dataclass(frozen=True)
class OutlineEntry:
    level: int
    title: str
    page: int


def outline(path: Path, limit: int = 500) -> list[OutlineEntry]:
    """The table of contents (bookmarks) of the PDF, at most ``limit`` entries."""
    with pymupdf.open(path) as document:
        toc = document.get_toc(simple=True)[:limit]
    return [
        OutlineEntry(level=int(lvl), title=str(title), page=int(page)) for lvl, title, page in toc
    ]


@dataclass(frozen=True)
class RenderedImage:
    image: bytes
    width: int
    height: int


def render_thumbnail(path: Path, width: int = 240, quality: int = 80) -> RenderedImage:
    """Render the first page of the PDF at ``path`` as a JPEG ``width`` pixels wide."""
    with pymupdf.open(path) as document:
        page = document[0]  # IndexError for a document without pages
        zoom = width / page.rect.width
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        return RenderedImage(
            image=pixmap.tobytes("jpg", jpg_quality=quality),
            width=pixmap.width,
            height=pixmap.height,
        )


def recognise_pages(path: Path, languages: str, dpi: int) -> list[str]:
    """Recognise the text of every page of the PDF at ``path`` with Tesseract."""
    with pymupdf.open(path) as document:
        return [
            clean_text(page.get_textpage_ocr(language=languages, dpi=dpi, full=True).extractText())
            for page in document
        ]
