# Demo

**[Open the demo](https://tak289.github.io/folianto/demo/)** and choose one of its users:

| User | Reads |
|---|---|
| `admin` | everything, and manages users, groups and libraries |
| `anna` | household, literature, law and history |
| `ben` | science, philosophy and special cases |
| `clara` | household, science, philosophy and special cases |
| `guest` | literature, law and history |

The password of all of them is `folianto-demo`.

Every visitor has their own demo. It runs completely in your browser, with an SQLite database:
what you change is stored only there, stays when you come back, and nobody else sees it. **Reset
the demo** in the corner of the page starts again. A new version of the demo also starts again.

The documents are public domain texts in English and German, from Plato to Einstein, and made-up
ones, such as a manual and an invoice. Every library has several books. Each looks different, and some are difficult on purpose: a scan, a book of
several hundred pages, a form, a damaged file. Their sources are listed in
[demo/SOURCES.md](https://github.com/tak289/folianto/blob/main/demo/SOURCES.md).

## What is different from an installation

The web interface is the real one. GitHub Pages has no server, so the API is replaced by a small
one in the browser. It has no LDAP, no search by meaning, no backups and no access for agents, and
it can read only the folders below `/srv/documents` that come with it. Installations use the server
and PostgreSQL; neither the demo's users nor its documents or its SQLite database are part of them.

## Building it

```sh
make demo        # needs Node.js, uv, Tesseract with German, and the Playwright browser
make test-demo   # a browser test of the result
python3 -m http.server -d frontend/build-demo    # http://localhost:8000/folianto/demo/
```

| Where | What |
|---|---|
| `demo/documents/`, `demo/texts/` | Layout and text of each document |
| `demo/render.js` | Makes the PDFs with Chromium |
| `demo/build_index.py` | Extracts text and thumbnails with Folianto's own code and writes the SQLite database |
| `frontend/src/demo/` | The API in the browser |
| `frontend/vite.demo.config.ts` | Builds the interface with that API instead of `src/lib/api/transport.ts` |

The **Docs** workflow builds and tests the demo for every pull request and publishes it with this
site from `main`. When the API changes, change `frontend/src/demo/demo-api.ts` too; its types come
from the same OpenAPI schema, so `npm run check` finds most differences.
