"""The process that reads one PDF file for :mod:`folianto.pdf`.

Reads a JSON request from standard input, limits itself, calls a function of
:mod:`folianto.pdf_reader` and writes a JSON answer to standard output.
"""

import base64
import ctypes
import dataclasses
import json
import os
import resource
import signal
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from folianto import pdf_reader

OPERATIONS: dict[str, Callable[..., Any]] = {
    "extract": pdf_reader.extract,
    "outline": pdf_reader.outline,
    "render_thumbnail": pdf_reader.render_thumbnail,
    "recognise_pages": pdf_reader.recognise_pages,
}

MAX_OUTPUT_BYTES = 256 << 20
MAX_OPEN_FILES = 64
PR_SET_PDEATHSIG = 1


def limits(memory_mb: int, timeout: float) -> dict[int, int]:
    """The resource limits of the process. The caller stops it when the time is over; the limit
    for processor time only matters if the caller is gone."""
    result = {
        resource.RLIMIT_CORE: 0,
        resource.RLIMIT_FSIZE: MAX_OUTPUT_BYTES,
        resource.RLIMIT_NOFILE: MAX_OPEN_FILES,
        resource.RLIMIT_CPU: (int(timeout) + 5) * (os.cpu_count() or 1),
    }
    if memory_mb > 0:
        result[resource.RLIMIT_AS] = memory_mb << 20
    return result


def confine(memory_mb: int, timeout: float) -> None:
    """Apply the limits for good, and end together with the parent process."""
    for kind, value in limits(memory_mb, timeout).items():
        _, hard = resource.getrlimit(kind)
        value = value if hard == resource.RLIM_INFINITY else min(value, hard)
        resource.setrlimit(kind, (value, value))
    if sys.platform == "linux":
        ctypes.CDLL(None).prctl(PR_SET_PDEATHSIG, signal.SIGKILL)


def plain(value: Any) -> Any:
    """Turn a result into something JSON can express."""
    if isinstance(value, list):
        return [plain(item) for item in value]
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {
            field.name: plain(getattr(value, field.name)) for field in dataclasses.fields(value)
        }
    if isinstance(value, bytes):
        return base64.b64encode(value).decode()
    return value


def answer(request: dict[str, Any]) -> dict[str, Any]:
    """Call the requested function; a failure becomes an ``error``."""
    try:
        function = OPERATIONS[request["operation"]]
        return {"result": plain(function(Path(request["path"]), **request["arguments"]))}
    except MemoryError:
        return {"error": "the file needs too much memory"}
    except Exception as error:
        return {"error": str(error) or type(error).__name__}


def main() -> None:
    request = json.load(sys.stdin)
    # MuPDF writes messages to standard output; keep them out of the answer.
    output = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)
    confine(request["memory_mb"], request["timeout"])
    with output:
        json.dump(answer(request), output)


if __name__ == "__main__":
    main()
