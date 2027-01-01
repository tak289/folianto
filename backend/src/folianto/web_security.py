"""Security headers of all responses.

The content security policy is the second line of defence against injected scripts: browsers run
only scripts that come from this server as files, plus the inline scripts that are part of the
pages themselves, recognised by their hash.
"""

import base64
import hashlib
import re
from collections.abc import Iterable
from pathlib import Path

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_INLINE_SCRIPT = re.compile(
    r"<script(?:\s+type=\"module\")?\s*>(.*?)</script\s*>", re.DOTALL | re.IGNORECASE
)

HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin",
    "Cross-Origin-Opener-Policy": "same-origin",
}
# For everything that is no web page, such as PDF files that the browser shows itself.
OTHER_POLICY = "frame-ancestors 'none'"


def script_hashes(html: str) -> set[str]:
    """The CSP sources that allow the inline scripts of a page."""
    return {
        f"'sha256-{base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()}'"
        for script in _INLINE_SCRIPT.findall(html)
    }


def page_policy(scripts: Iterable[str] = (), origins: Iterable[str] = ()) -> str:
    """The content security policy of a web page with these inline scripts (hashes).

    ``origins`` are other servers whose scripts, styles and images the page may load.
    """
    extra = "".join(f" {origin}" for origin in sorted(origins))
    hashes = "".join(f" {source}" for source in sorted(scripts))
    return "; ".join(
        [
            "default-src 'none'",
            # PDF.js decodes some image formats with WebAssembly.
            f"script-src 'self' 'wasm-unsafe-eval'{hashes}{extra}",
            # Svelte and PDF.js set style attributes.
            f"style-src 'self' 'unsafe-inline'{extra}",
            f"img-src 'self' data: blob:{extra}",
            "font-src 'self' data: blob:",
            "connect-src 'self'",
            "worker-src 'self' blob:",
            "manifest-src 'self'",
            "form-action 'self'",
            "base-uri 'none'",
            "frame-ancestors 'none'",
        ]
    )


def site_policy(static_dir: Path | None) -> str:
    """The policy for the pages of the built frontend in ``static_dir``."""
    hashes: set[str] = set()
    if static_dir is not None and static_dir.is_dir():
        for page in static_dir.rglob("*.html"):
            hashes |= script_hashes(page.read_text(encoding="utf-8"))
    return page_policy(hashes)


class SecurityHeaders:
    """ASGI middleware that adds the headers; those a response already has stay as they are."""

    def __init__(self, app: ASGIApp, policy: str) -> None:
        self.app = app
        self.policy = policy

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                is_page = headers.get("content-type", "").startswith("text/html")
                headers.setdefault(
                    "Content-Security-Policy", self.policy if is_page else OTHER_POLICY
                )
                for name, value in HEADERS.items():
                    headers.setdefault(name, value)
            await send(message)

        await self.app(scope, receive, send_with_headers)
