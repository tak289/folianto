"""Prepare the end-to-end test: an empty database and a folder with sample PDFs.

Run with the backend's environment: ``uv run --project ../backend python e2e/prepare.py``.
Refuses to touch a database whose name does not end in ``_e2e``.
"""

import base64
import logging
import os
import sys
from pathlib import Path

import psycopg
import pymupdf

log = logging.getLogger("folianto.e2e")

# A scanned page as many scanners store it: a black square in JBIG2 encoding (64 x 64 pixels,
# made with jbig2enc). PDF.js needs an extra decoder for it.
JBIG2_SQUARE = base64.b64decode(
    "AAAAADAAAQAAABMAAABAAAAAQAAAAAAAAAAAAQAAAAAAASYAAQAAADAAAABAAAAAQAAAAAAAAAAAAAAD//3/"
    "Av7+/qojeuduL1nHptI//3//f/9veMJg/6w="
)

PAGES = {
    "Waschmaschine WTX.pdf": [
        "Inhalt\n\n1 Sicherheit\n2 Bedienung",
        "Bedienung der Waschmaschine\n\nLegen Sie die Wäsche in die Trommel und schließen "
        "Sie die Tür. Wählen Sie das Programm und drücken Sie Start.",
    ],
    "coffee_maker_manual.pdf": [
        "Descaling the coffee maker\n\nDescale the machine every month to keep the water flowing.",
    ],
}


def reset_database(url: str) -> None:
    if not url.rsplit("/", 1)[-1].endswith("_e2e"):
        sys.exit(f"refusing to reset {url!r}: the database name must end in _e2e")
    with psycopg.connect(url.replace("postgresql+psycopg://", "postgresql://")) as conn:
        conn.execute("DROP SCHEMA public CASCADE")
        conn.execute("CREATE SCHEMA public")
    log.info("database reset")


def write_library(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name, pages in PAGES.items():
        with pymupdf.open() as document:
            for text in pages:
                page = document.new_page()
                page.insert_textbox(pymupdf.Rect(50, 50, 550, 800), text, fontsize=12)
            document.save(folder / name)
    write_scan(folder / "scanned_invoice.pdf")
    log.info("sample library written to %s", folder)


def write_scan(path: Path) -> None:
    """A page that is one JBIG2 image, with an invisible text layer so that it can be found."""
    with pymupdf.open() as document:
        page = document.new_page(width=400, height=400)
        pixels = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 64, 64))
        pixels.clear_with(0)
        image = page.insert_image(page.rect, pixmap=pixels)
        document.update_stream(image, JBIG2_SQUARE, compress=False)
        document.update_object(
            image,
            "<</Type/XObject/Subtype/Image/Width 64/Height 64/ColorSpace/DeviceGray"
            "/BitsPerComponent 1/Filter/JBIG2Decode>>",
        )
        page.insert_text((50, 50), "Scanned invoice: Rechnungsnummer 4711", render_mode=3)
        document.save(path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    reset_database(os.environ["FOLIANTO_DATABASE_URL"])
    write_library(Path(os.environ["E2E_LIBRARY"]))
