"""Real-world PDFs: public manuals, downloaded from their publishers' own websites.

The files are not part of the repository. Set ``FOLIANTO_TEST_MANUALS`` to a folder for them;
missing files are downloaded there once and checked against their SHA-256. Without the
variable these tests are skipped.
"""

import hashlib
import os
import time
from dataclasses import dataclass
from pathlib import Path

import httpx2 as httpx
import pytest

from folianto.language import detect_language
from folianto.pdf import extract
from folianto.titles import display_title, is_junk_title

MANUALS_DIR = os.environ.get("FOLIANTO_TEST_MANUALS")


@dataclass(frozen=True)
class Manual:
    file_name: str  # the name it gets in the library; titles fall back to it
    url: str
    sha256: str
    pages: int
    metadata_title: str | None
    title: str
    language: str


MANUALS = [
    Manual(
        "CATAN Spielanleitung.pdf",
        "https://www.catan.de/sites/default/files/2021-07/695217_catan_basisjubi25_manual_web_0.pdf",
        "9af1ca3d41f0d79e3f19035456cc7e75c1962fa5aafced715f10b7ca98a55b23",
        pages=7,
        metadata_title="695217_CAT_BasisJubi25_Manual_INT_200313.indd",  # layout file
        title="CATAN Spielanleitung",
        language="de",
    ),
    Manual(
        "CATAN_Almanach.pdf",
        "https://www.catan.de/sites/default/files/2021-07/Catan_Basisspiel_Almanach.pdf",
        "9d8d0607326f82ea7bfda11aafa5be65aaffe41f043ae996f6d72f30e92c049f",
        pages=20,
        metadata_title=None,
        title="CATAN Almanach",
        language="de",
    ),
    Manual(
        "Shure SM58 User Guide.pdf",
        "https://pubs.shure.com/view/guide/SM58/en-US.pdf",
        "5932523424328412b0b7c0adb28e9cc25d73b9d15c1a3d5db1e59e6a94360344",
        pages=7,
        metadata_title="SM58",  # a model number alone
        title="Shure SM58 User Guide",
        language="en",
    ),
    Manual(
        "Shure_SM58_Bedienungsanleitung.pdf",
        "https://pubs.shure.com/view/guide/SM58/de-DE.pdf",
        "9ccee5a5cb526c20a3282d1edad1cd9aae39315577c718ecff2d7866782ba0f4",
        pages=7,
        metadata_title="SM58",
        title="Shure SM58 Bedienungsanleitung",
        language="de",
    ),
    Manual(
        "Bosch GSR 12V-31 Original instructions.pdf",
        "https://www.bosch-professional.com/binary/manualsmedia/o631392v21_160992AG1B_202601.pdf",
        "eab60c08831d2056794633c4f44ac877d5826ff18a4ebcf4954cf2eaa861fedb",
        pages=65,
        metadata_title="160992AG1B_202601",  # article number and date
        title="Bosch GSR 12V-31 Original instructions",
        language="en",
    ),
    Manual(
        "Bosch-GDR-12V-110-Originalbetriebsanleitung.pdf",
        "https://www.bosch-professional.com/binary/manualsmedia/o656909v21_160992AG80_202606.pdf",
        "071f5276f1381011b9b07b4588302e4c722d9a48d9aeba6759a55a2dd43807c3",
        pages=197,
        metadata_title="160992AG80_202606",
        title="Bosch GDR 12V 110 Originalbetriebsanleitung",
        language="de",
    ),
    Manual(
        "Miele WWB 360 Gebrauchsanweisung.pdf",
        "https://media.miele.com/downloads/40/68/01_C7F128283BB01FE08DC0221875F64068.pdf",
        "29b5dbc9ce011e02917035122431ef14afc6fa6534e22cd8df335c6ce45468d5",
        pages=80,
        metadata_title="WWB 360-DE-de-002",
        title="WWB 360-DE-de-002",
        language="de",
    ),
    Manual(
        "Miele WEE 385 Operating instructions.pdf",
        "https://media.miele.com/downloads/00/29/00_C7F1282855F71EDFABC6ADAD152C0029.pdf",
        "8803fc8b651080c2c019843f00a3a4342528e6f7fa38bdb26500fc9c0acd8bfd",
        pages=76,
        metadata_title="WEE 385-GB-en",
        title="WEE 385-GB-en",
        language="en",
    ),
]


def download(url: str, attempts: int = 4, wait: float = 5.0) -> bytes:
    """The file at ``url``; brief outages of the publisher's server are retried."""
    for attempt in range(1, attempts + 1):
        try:
            response = httpx.get(url, follow_redirects=True, timeout=120)
            if response.status_code < 500 or attempt == attempts:
                response.raise_for_status()
                return response.content
        except httpx.TransportError:
            if attempt == attempts:
                raise
        time.sleep(wait * attempt)
    raise AssertionError("unreachable")


def fetch(manual: Manual) -> Path:
    """The manual's file in the cache folder, downloaded if it is not there yet."""
    if not MANUALS_DIR:
        pytest.skip("FOLIANTO_TEST_MANUALS not set")
    path = Path(MANUALS_DIR).resolve() / manual.file_name
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        partial = path.with_name(path.name + ".part")
        partial.write_bytes(download(manual.url))
        partial.replace(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    assert digest == manual.sha256, f"{manual.url} changed; update the checksum and expectations"
    return path


@pytest.mark.parametrize("manual", MANUALS, ids=lambda manual: manual.file_name)
def test_public_manual(manual: Manual) -> None:
    extracted = extract(fetch(manual))
    assert len(extracted.pages) == manual.pages
    assert extracted.title == manual.metadata_title
    assert display_title(extracted.title, manual.file_name) == manual.title
    assert detect_language(" ".join(extracted.pages)) == manual.language


def test_junk_titles_of_public_manuals_are_recognised() -> None:
    """The manuals above whose metadata title is replaced."""
    replaced = [m.metadata_title for m in MANUALS if m.title != m.metadata_title]
    assert replaced and all(is_junk_title(title) for title in replaced)


def test_download_retries_server_errors(monkeypatch: pytest.MonkeyPatch) -> None:
    request = httpx.Request("GET", "https://example.org/a.pdf")
    answers: list[httpx.Response | Exception] = [
        httpx.ConnectError("down", request=request),
        httpx.Response(503, request=request),
        httpx.Response(200, content=b"%PDF", request=request),
    ]

    def get(url: str, **kwargs: object) -> httpx.Response:
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(httpx, "get", get)
    assert download("https://example.org/a.pdf", wait=0) == b"%PDF"
    answers.extend([httpx.Response(503, request=request)] * 2)
    with pytest.raises(httpx.HTTPStatusError):
        download("https://example.org/a.pdf", attempts=2, wait=0)
    answers.append(httpx.Response(404, request=request))
    with pytest.raises(httpx.HTTPStatusError):
        download("https://example.org/a.pdf", wait=0)
    answers.extend([httpx.ConnectError("down", request=request)] * 2)
    with pytest.raises(httpx.ConnectError):
        download("https://example.org/a.pdf", attempts=2, wait=0)
