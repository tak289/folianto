"""PDF files are read in a separate process with limits."""

import io
import json
import os
import resource
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from folianto import pdf, pdf_process, pdf_reader
from folianto.config import get_settings
from folianto.pdf import PdfError, PdfTimeoutError
from tests.helpers import GERMAN, make_pdf, make_scan
from tests.test_ocr import needs_tesseract


def nested_forms(path: Path, depth: int, copies: int = 10) -> Path:
    """A tiny PDF that draws the same text ``copies ** depth`` times."""

    def stream(entries: bytes, body: bytes) -> bytes:
        return b"<<%s/Length %d>>stream\n%s\nendstream" % (entries, len(body), body)

    form = b"/Type/XObject/Subtype/Form/BBox[0 0 200 200]/Resources<<%s>>"
    objects = [
        b"<</Type/Catalog/Pages 2 0 R>>",
        b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
        b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R"
        b"/Resources<</XObject<</X 6 0 R>>>>>>",
        stream(b"", b"/X Do\n" * copies),
        b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ]
    for number in range(7, 6 + depth):
        objects.append(stream(form % (b"/XObject<</X %d 0 R>>" % number), b"/X Do\n" * copies))
    objects.append(stream(form % b"/Font<</F 5 0 R>>", b"BT /F 9 Tf 10 10 Td (hello) Tj ET"))
    data = b"%PDF-1.4\n"
    offsets = []
    for number, content in enumerate(objects, start=1):
        offsets.append(len(data))
        data += b"%d 0 obj" % number + content + b"endobj\n"
    table = b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    data += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1) + table
    data += b"trailer<</Size %d/Root 1 0 R>>\n" % (len(objects) + 1)
    data += b"startxref\n%d\n%%%%EOF" % (len(data) - data[::-1].index(b"ferx") - 4)
    path.write_bytes(data)
    return path


def test_a_file_that_takes_too_long_is_given_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    harmless = nested_forms(tmp_path / "small.pdf", 2)
    assert pdf.extract(harmless).pages[0].count("hello") >= 1
    bomb = nested_forms(tmp_path / "bomb.pdf", 9)
    monkeypatch.setattr(pdf, "QUICK_TIMEOUT_SECONDS", 1)
    monkeypatch.setenv("FOLIANTO_PDF_TIMEOUT_SECONDS", "1")
    get_settings.cache_clear()
    for read in (pdf.extract, pdf.render_thumbnail):
        started = time.monotonic()
        with pytest.raises(PdfTimeoutError, match="longer than 1 s"):
            read(bomb)
        assert time.monotonic() - started < 4


def test_reading_does_not_hold_up_the_application(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(pdf, "QUICK_TIMEOUT_SECONDS", 1)
    bomb = nested_forms(tmp_path / "bomb.pdf", 9)

    def render() -> None:
        with pytest.raises(PdfTimeoutError):
            pdf.render_thumbnail(bomb)

    thread = threading.Thread(target=render)
    thread.start()
    longest, last = 0.0, time.monotonic()
    while thread.is_alive():
        time.sleep(0.01)
        now = time.monotonic()
        longest, last = max(longest, now - last), now
    assert longest < 0.5


def test_memory_is_limited(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = make_pdf(tmp_path / "a.pdf", [GERMAN])
    monkeypatch.setenv("FOLIANTO_PDF_MEMORY_MB", "20")
    get_settings.cache_clear()
    with pytest.raises(PdfError):
        pdf.render_thumbnail(path, width=20_000)


def test_the_process_gets_no_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FOLIANTO_DATABASE_URL", "secret")
    monkeypatch.setenv("PGPASSWORD", "secret")
    monkeypatch.setenv("LC_ALL", "C.UTF-8")
    environment = pdf._environment()
    assert "secret" not in environment.values()
    assert environment["LC_ALL"] == "C.UTF-8"
    assert environment["PATH"] == os.environ["PATH"]


def test_errors_and_crashes_are_reported(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "broken.pdf").write_bytes(b"no PDF")
    with pytest.raises(PdfError, match=r"."):
        pdf.extract(tmp_path / "broken.pdf")
    monkeypatch.setattr(pdf, "_command", lambda: ["/bin/sh", "-c", "kill -SEGV $$"])
    with pytest.raises(PdfError, match="stopped unexpectedly"):
        pdf.extract(tmp_path / "broken.pdf")


def test_outline(tmp_path: Path) -> None:
    path = make_pdf(tmp_path / "a.pdf", ["a", "b"], toc=[(1, "One", 1), (2, "Two", 2)])
    assert pdf.outline(path) == [pdf.OutlineEntry(1, "One", 1), pdf.OutlineEntry(2, "Two", 2)]
    assert len(pdf.outline(path, limit=1)) == 1


@needs_tesseract
def test_recognise_pages(tmp_path: Path) -> None:
    [text] = pdf.recognise_pages(make_scan(tmp_path / "scan.pdf", [GERMAN]), "deu+eng", 300)
    assert "Waschmaschine" in text


def test_command_ignores_the_current_directory(monkeypatch: pytest.MonkeyPatch) -> None:
    assert pdf._command()[1:] == ["-P", "-m", "folianto.pdf_process"]

    class Flags:
        isolated = 1

    monkeypatch.setattr(sys, "flags", Flags())
    assert pdf._command()[1] == "-I"


def test_one_recognition_at_a_time(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    active, peak = 0, 0
    guard = threading.Lock()

    def run(operation: str, path: Path, timeout: float, **arguments: Any) -> list[str]:
        nonlocal active, peak
        with guard:
            active += 1
            peak = max(peak, active)
        time.sleep(0.05)
        with guard:
            active -= 1
        return []

    monkeypatch.setattr(pdf, "_run", run)
    threads = [
        threading.Thread(target=pdf.recognise_pages, args=(tmp_path / "a.pdf", "eng", 72))
        for _ in range(3)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert peak == 1


# --- the code that runs in the process ---------------------------------------------------------


def test_limits() -> None:
    limits = pdf_process.limits(100, 10)
    assert limits[resource.RLIMIT_AS] == 100 << 20
    assert limits[resource.RLIMIT_CORE] == 0
    assert resource.RLIMIT_AS not in pdf_process.limits(0, 10)


def test_confine_applies_the_limits() -> None:
    code = (
        "import resource; from folianto.pdf_process import confine; confine(500, 10);"
        "print(resource.getrlimit(resource.RLIMIT_AS), resource.getrlimit(resource.RLIMIT_CORE))"
    )
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert done.stdout.strip() == f"({500 << 20}, {500 << 20}) (0, 0)"


def test_answer(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = str(make_pdf(tmp_path / "a.pdf", [GERMAN], title="Handbuch", toc=[(1, "One", 1)]))
    request: dict[str, Any] = {"operation": "extract", "path": path, "arguments": {}}
    assert pdf_process.answer(request)["result"]["title"] == "Handbuch"
    outline = pdf_process.answer({**request, "operation": "outline"})
    assert outline == {"result": [{"level": 1, "title": "One", "page": 1}]}
    image = pdf_process.answer({**request, "operation": "render_thumbnail"})["result"]["image"]
    assert image.startswith("/9j/")  # JPEG in Base64
    assert "error" in pdf_process.answer({**request, "path": "/missing.pdf"})

    def no_memory(path: Path) -> None:
        raise MemoryError

    monkeypatch.setitem(pdf_process.OPERATIONS, "extract", no_memory)
    assert pdf_process.answer(request) == {"error": "the file needs too much memory"}


def test_main(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = make_pdf(tmp_path / "a.pdf", [GERMAN])
    request = {
        "operation": "extract",
        "path": str(path),
        "arguments": {},
        "memory_mb": 0,
        "timeout": 5,
    }
    confined: list[tuple[int, float]] = []
    monkeypatch.setattr(pdf_process, "confine", lambda *args: confined.append(args))
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(request)))
    saved = os.dup(1)
    with (tmp_path / "out.json").open("w") as out:
        os.dup2(out.fileno(), 1)
        try:
            pdf_process.main()
        finally:
            os.dup2(saved, 1)
            os.close(saved)
    assert "Waschmaschine" in json.loads((tmp_path / "out.json").read_text())["result"]["pages"][0]
    assert confined == [(0, 5)]


@needs_tesseract
def test_reader_recognises_a_scan(tmp_path: Path) -> None:
    [text] = pdf_reader.recognise_pages(make_scan(tmp_path / "a.pdf", [GERMAN]), "deu+eng", 300)
    assert "Waschmaschine" in text
