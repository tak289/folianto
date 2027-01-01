"""Test helpers: sample documents and API shortcuts."""

from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx2 as httpx
import pymupdf

if TYPE_CHECKING:
    from collections.abc import Sequence

    from sqlalchemy.ext.asyncio import AsyncSession

ADMIN_PASSWORD = "admin-password"
USER_PASSWORD = "user-password"
SETUP_CODE = "test-setup-code"


async def login(http: httpx.AsyncClient, username: str, password: str) -> None:
    response = await http.post("/api/v1/session", json={"username": username, "password": password})
    assert response.status_code == 200, response.text


def make_pdf(
    path: Path,
    pages: list[str],
    title: str = "",
    author: str = "",
    toc: list[tuple[int, str, int]] | None = None,
) -> Path:
    """Write a PDF with one page per text (empty text: page without a text layer)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open() as document:
        for content in pages:
            page = document.new_page()
            if content:
                page.insert_textbox(pymupdf.Rect(50, 50, 550, 800), content, fontsize=11)
        document.set_metadata({"title": title, "author": author})
        if toc:
            document.set_toc([list(entry) for entry in toc])
        document.save(path)
    return path


GERMAN = (
    "Bedienungsanleitung für die Waschmaschine. Bitte lesen Sie diese Anleitung vor dem "
    "ersten Gebrauch sorgfältig durch und bewahren Sie sie für späteres Nachschlagen auf. "
    "Die Trommel darf nur mit geschlossener Tür betrieben werden. Modell WTX-4711."
)
ENGLISH = (
    "Operating instructions for the coffee machine. Please read these instructions carefully "
    "before using the appliance for the first time and keep them for future reference. "
    "Descale the boiler regularly. Model CM-0815."
)


class Issuer:
    """A local OAuth authorization server for tests: signs JWTs and serves its JWKS."""

    def __init__(self, url: str = "https://idp.example.org/application/o/folianto/") -> None:
        from cryptography.hazmat.primitives.asymmetric import rsa
        from jwt.algorithms import RSAAlgorithm

        self.url = url
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        jwk = RSAAlgorithm.to_jwk(self.key.public_key(), as_dict=True)
        self.jwks = {"keys": [{**jwk, "kid": "key-1", "use": "sig", "alg": "RS256"}]}
        self.requests: list[str] = []

    def token(self, kid: str = "key-1", **claims: Any) -> str:
        import time

        import jwt

        payload = {
            "iss": self.url,
            "sub": "subject-1",
            "aud": "folianto",
            "exp": int(time.time()) + 300,
            "scope": "openid documents:read",
            "preferred_username": "Reader",
            **claims,
        }
        return jwt.encode(payload, self.key, algorithm="RS256", headers={"kid": kid})

    def transport(self) -> httpx.MockTransport:
        def handle(request: httpx.Request) -> httpx.Response:
            self.requests.append(str(request.url))
            path = request.url.path
            if path.endswith("/.well-known/openid-configuration"):
                return httpx.Response(200, json={"jwks_uri": self.url + "jwks/"})
            if path.endswith("/jwks/"):
                return httpx.Response(200, json=self.jwks)
            return httpx.Response(404)

        return httpx.MockTransport(handle)


async def indexed_library(db: "AsyncSession", folder: Path, group_ids: list[int]) -> int:
    """A library of two indexed manuals (German, two pages; English, one page)."""
    from sqlalchemy import select

    from folianto import libraries
    from folianto.indexing import index_document
    from folianto.models import Document
    from folianto.scanner import scan_folder

    make_pdf(
        folder / "washer.pdf",
        ["Inhalt", GERMAN],
        title="Waschmaschine WTX",
        author="ACME",
        toc=[(1, "Inhalt", 1), (1, "Bedienung", 2)],
    )
    make_pdf(folder / "sub" / "coffee.pdf", [ENGLISH], title="Untitled")
    library = await libraries.save_library(
        db,
        None,
        name="Manuals",
        description="Test manuals",
        folders=[str(folder)],
        group_ids=group_ids,
    )
    await scan_folder(db, library.folders[0])
    for document in await db.scalars(select(Document)):
        await index_document(db, document)
    await db.commit()
    return library.id


def make_scan(path: Path, pages: list[str]) -> Path:
    """Write a PDF whose pages are images of text, like a scan without a text layer."""
    source = make_pdf(path.with_suffix(".source.pdf"), pages)
    path.parent.mkdir(parents=True, exist_ok=True)
    with pymupdf.open(source) as document, pymupdf.open() as scan:
        for page in document:
            pixmap = page.get_pixmap(dpi=200)
            target = scan.new_page(width=page.rect.width, height=page.rect.height)
            target.insert_image(target.rect, pixmap=pixmap)
        scan.save(path)
    source.unlink()
    return path


class FakeEmbedder:
    """Embeds texts by the concepts they mention, so tests can search by meaning."""

    CONCEPTS = (
        ("wasch", "wäsche", "trommel", "laundry", "washing"),
        ("kaffee", "coffee", "espresso", "boiler"),
        ("auto", "car", "engine"),
    )

    def __init__(self, dimensions: int = 4, model: str = "fake") -> None:
        self.dimensions = dimensions
        self.model = model
        self.calls: list[list[str]] = []

    async def embed(self, texts: "Sequence[str]") -> list[list[float]]:
        self.calls.append(list(texts))
        vectors = []
        for value in texts:
            lower = value.lower()
            vector = [float(sum(lower.count(word) for word in words)) for words in self.CONCEPTS]
            vector.append(0.1)  # never a zero vector
            vectors.append((vector + [0.0] * self.dimensions)[: self.dimensions])
        return vectors
