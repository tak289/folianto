"""Text, outline, thumbnails and OCR of PDF files, read in a separate process.

PDF files come from anywhere. A broken or malicious one can keep the parser busy for hours, use
up the memory or exploit a bug in it. Each file is therefore read by a short-lived process
(:mod:`folianto.pdf_process`) that is stopped after a time limit, may use only so much memory
and does not get Folianto's secrets in its environment.
"""

import base64
import contextlib
import hashlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
from pathlib import Path
from typing import Any

from folianto.config import get_settings
from folianto.pdf_reader import ExtractedDocument, OutlineEntry, RenderedImage, clean_text

__all__ = [
    "ExtractedDocument",
    "OutlineEntry",
    "PdfError",
    "PdfTimeoutError",
    "RenderedImage",
    "clean_text",
    "extract",
    "outline",
    "recognise_pages",
    "render_thumbnail",
    "sha256",
]

# Someone may be waiting for a thumbnail or an outline.
QUICK_TIMEOUT_SECONDS = 20
# Everything the process gets to see of the environment; above all, no FOLIANTO_* settings.
ENVIRONMENT = ("PATH", "HOME", "LANG", "TZ", "TMPDIR", "TESSDATA_PREFIX", "LD_LIBRARY_PATH")

# OCR uses all processors, so one document at a time is fastest.
_ocr = threading.Lock()


class PdfError(RuntimeError):
    """The file could not be read."""


class PdfTimeoutError(PdfError):
    """Reading the file took too long."""


def _command() -> list[str]:
    # Keep the current directory out of the module search path, as the packages do.
    isolation = "-I" if sys.flags.isolated else "-P"
    return [sys.executable, isolation, "-m", "folianto.pdf_process"]


def _environment() -> dict[str, str]:
    return {
        name: value
        for name, value in os.environ.items()
        if name in ENVIRONMENT or name.startswith(("LC_", "OMP_", "PYTHON"))
    }


def _run(operation: str, path: Path, timeout: float, **arguments: Any) -> Any:
    """Run one function of :mod:`folianto.pdf_reader` in a new process and return its result."""
    request = {
        "operation": operation,
        "path": str(path),
        "arguments": arguments,
        "memory_mb": get_settings().pdf_memory_mb,
        "timeout": timeout,
    }
    # The answer goes through a file: its size is limited, and nothing has to be read meanwhile.
    with tempfile.TemporaryFile() as output:
        process = subprocess.Popen(  # noqa: S603 - a fixed command
            _command(),
            stdin=subprocess.PIPE,
            stdout=output,
            stderr=subprocess.DEVNULL,
            env=_environment(),
            cwd="/",
            start_new_session=True,
        )
        try:
            process.communicate(json.dumps(request).encode(), timeout=timeout)
        except subprocess.TimeoutExpired as error:
            raise PdfTimeoutError(f"reading the file took longer than {timeout:g} s") from error
        finally:
            _stop(process)
        output.seek(0)
        return _result(process.returncode, output.read())


def _stop(process: "subprocess.Popen[bytes]") -> None:
    """End the process and everything it may have started."""
    with contextlib.suppress(ProcessLookupError):
        os.killpg(process.pid, signal.SIGKILL)
    process.wait()


def _result(returncode: int, output: bytes) -> Any:
    try:
        answer = json.loads(output)
    except ValueError as error:
        # Killed by a limit or crashed. MuPDF often reports a lack of memory this way.
        raise PdfError(
            f"the PDF reader stopped unexpectedly (exit status {returncode}); "
            "the file may be damaged or need too much memory"
        ) from error
    if "error" in answer:
        raise PdfError(str(answer["error"]))
    return answer["result"]


def extract(path: Path) -> ExtractedDocument:
    """Extract the text of every page and the title and author metadata."""
    return ExtractedDocument(**_run("extract", path, get_settings().pdf_timeout_seconds))


def outline(path: Path, limit: int = 500) -> list[OutlineEntry]:
    """The table of contents (bookmarks) of the PDF, at most ``limit`` entries."""
    entries = _run("outline", path, QUICK_TIMEOUT_SECONDS, limit=limit)
    return [OutlineEntry(**entry) for entry in entries]


def render_thumbnail(path: Path, width: int = 240, quality: int = 80) -> RenderedImage:
    """Render the first page of the PDF at ``path`` as a JPEG ``width`` pixels wide."""
    answer = _run("render_thumbnail", path, QUICK_TIMEOUT_SECONDS, width=width, quality=quality)
    return RenderedImage(**{**answer, "image": base64.b64decode(answer["image"])})


def recognise_pages(path: Path, languages: str, dpi: int) -> list[str]:
    """Recognise the text of every page of the PDF at ``path`` with Tesseract."""
    timeout = get_settings().ocr_timeout_minutes * 60
    with _ocr:
        pages = _run("recognise_pages", path, timeout, languages=languages, dpi=dpi)
    return [str(page) for page in pages]


def sha256(path: Path, chunk_size: int = 1 << 20) -> str:
    """Return the SHA-256 checksum of a file, reading it in chunks."""
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()
