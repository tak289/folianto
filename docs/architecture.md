# Architecture

Folianto is a single Python application with a static web frontend, backed by PostgreSQL.

```
 browser ──HTTP(S)──▶ app (FastAPI + uvicorn) ──▶ PostgreSQL ◀── worker (Procrastinate)
                        │  /api/v1/*   JSON API                    │
                        │  /*          static frontend             │
                        └──────── read-only ──▶ library folders ◀──┘
```

## Components

| Component | Technology | Role |
|---|---|---|
| API server | FastAPI, uvicorn, pydantic | All business logic, versioned JSON API under `/api/v1`, OpenAPI 3.1 schema and Swagger UI (`/api/docs`), serves the built frontend. Optional HTTPS via `FOLIANTO_TLS_CERT` / `FOLIANTO_TLS_KEY`, or with a self-signed certificate that Folianto creates and renews (`FOLIANTO_TLS_SELF_SIGNED`). |
| Database | PostgreSQL, SQLAlchemy 2 (async), psycopg 3, Alembic | Metadata, users, libraries, extracted text and full-text index. Migrations ship inside the package. |
| Job queue | Procrastinate (on PostgreSQL) | Background work: scanning library folders, extracting text, OCR of scans, embeddings, backups, LDAP synchronisation and the periodic rescan. Finished jobs are deleted after a day, failed ones after 30 days. No extra broker needed. |
| Semantic search | pgvector, any OpenAI-compatible embeddings endpoint | Optional. The worker stores one embedding per page; search combines full-text and semantic rankings by reciprocal rank fusion. The embedding table is created at start for the configured model, not by migrations, because the extension is optional. |
| OCR | Tesseract (through PyMuPDF) | Recognises the text of scans without a text layer, page by page, in the worker: one document at a time, next to the other jobs, so that a batch of scans does not hold them up. Optional: without Tesseract, scans stay marked as needing OCR. |
| Document processing | PyMuPDF, py3langid | Reads PDFs (text per page, title, author) and renders a thumbnail of the first page, stored in the database. Files are only opened for reading. Detects the language of each document. |
| Search | PostgreSQL full-text search | Each page is stored with two `tsvector` columns: one with the stemming of the document's language (e.g. `german`), one without (`simple`, for names and model numbers). Both are GIN-indexed; ranking with `ts_rank_cd`, snippets with `ts_headline`. |
| Authentication | argon2-cffi, PyJWT | Local users with Argon2id password hashes. Logins are server-side sessions; the browser holds an HttpOnly cookie with a random token, the database only its SHA-256 hash. Agents and scripts use read-only Bearer tokens: personal access tokens (stored hashed) or access tokens of an external OAuth 2.1 identity provider, checked against its JWKS. Folianto never issues OAuth tokens. |
| MCP server | MCP Python SDK | Read-only tools and resources for AI agents at `/mcp` (stateless Streamable HTTP) and over stdio, on top of the same services as the REST API. See [agents.md](agents.md). |
| Frontend | SvelteKit, TypeScript, adapter-static, PDF.js | Thin UI on top of the API. Types are generated from the OpenAPI schema (`make api-types`); requests go through `openapi-fetch`. The build also contains the Swagger UI assets and the decoders, character maps and fonts of PDF.js, so no CDN is needed. |
| Logging | `logging` (backend), `#lib/logger.ts` (frontend) | Structured messages with fields, text or JSON output. The frontend logger keeps recent entries for the About page; debug output is switched on with `?debug=1`. |
| Configuration | pydantic-settings | Environment variables prefixed `FOLIANTO_` (or a `.env` file). |

One command-line entry point, `folianto`, runs every process: `serve`, `worker`, `migrate`,
`openapi`.

## Data model

```
users ─┬─ user_groups ── groups ── library_groups ─┬─ libraries ── library_folders ── documents ── pages
       └─ sessions                                  └─ (read access)
```

- A **library** has one or more **folders**; a **document** belongs to a folder and is identified
  by its path relative to it. Its status is `pending`, `indexed` or `failed`.
  A document whose content could not be indexed is tried again when its file changes or when an
  administrator asks for it, one whose file could not be read with every scan.
- The scanner compares the files on disk with the documents by size and modification time:
  new and changed files are queued for indexing, vanished ones are deleted with their pages.
  Documents are kept if their folder cannot be read or is suddenly empty, as it is when a
  network share is not mounted.
- Users read the libraries of their groups; administrators read all. Everything a user can
  search or open is filtered through this rule, and document files are only served from inside
  their library folder (symbolic links leading outside are refused).

## Deployment

- **Docker Compose:** one image runs as `app` (web server, runs migrations on start) and
  `worker`; PostgreSQL is a separate service. Library folders are read-only volumes;
  configuration, data and backups are bind-mounted folders (see [operations](operations.md)).
- **Backups:** the worker dumps the database with `pg_dump` into the backup directory, on a
  schedule (a periodic task of the job queue) or on request through the API.
- **Native packages:** systemd units `folianto.service` and `folianto-worker.service`, run as the
  user `folianto` in a sandbox where the whole file system is read-only. See
  [packaging/README.md](https://github.com/tak289/folianto/blob/main/packaging/README.md).

## Principles

- **Read-only documents.** Library folders are mounted read-only; derived data lives in the
  database.
- **Libraries.** A library groups one or more folders; groups of users receive read access per
  library.
- **Authentication at the edge.** OAuth/OIDC is expected in a reverse proxy in front of Folianto;
  local users and LDAP are handled by the application. LDAP users are created on their first
  login, and their Folianto groups follow their LDAP groups (see [LDAP](ldap.md)).
- **API first.** The frontend uses only the public API.

## Folder layout

```
backend/
  pyproject.toml, uv.lock     project metadata and locked dependencies
  alembic.ini                 Alembic config for development commands
  src/folianto/
    app.py                    FastAPI application factory
    cli.py                    `folianto` command (serve, worker, migrate, backup, restore, mcp,
                              healthcheck, setup-code, openapi)
    config.py                 settings (FOLIANTO_* environment variables)
    db.py                     engine and session handling
    logs.py                   logging configuration (text or JSON)
    models.py                 database tables (SQLAlchemy)
    security.py               password hashing, session tokens
    throttle.py               limits failed logins
    web_security.py           security headers of every response
    accounts.py               setup, users, sessions
    libraries.py              libraries, access rules, safe file paths
    scanner.py                finds new, changed and removed files
    pdf.py, pdf_process.py    runs the PDF reader in a separate, limited process
    pdf_reader.py, language.py  text extraction, thumbnails, OCR, language detection
    titles.py                 readable titles from metadata or file names
    thumbnails.py             first-page thumbnails (stored, rendered on demand)
    indexing.py               stores extracted pages for search
    search.py                 full-text and hybrid search
    semantic.py               embeddings (pgvector) and search by meaning
    tls.py                    self-signed certificates for HTTPS
    documents.py              reading documents and page text with access checks
    tokens.py, oauth.py       personal access tokens, external OAuth token validation
    ldap.py                   login with directory accounts and their synchronisation
    auth.py                   who is calling (session, token, OAuth) and what it may do
    mcp_server.py             MCP tools, resources, prompt; /mcp endpoint; stdio
    jobs.py                   Procrastinate app and tasks (scan, index, OCR, embed, backup, LDAP
                              synchronisation, periodic ones)
    backups.py                database backups with pg_dump, restore with pg_restore
    ocr.py                    OCR of scans with Tesseract
    api/v1/                   versioned API routes and their schemas
    migrations/               Alembic migrations (bundled with the package)
  tests/                      pytest suite (database tests need FOLIANTO_TEST_DATABASE_URL)
frontend/
  vite.config.ts              SvelteKit and Vite configuration
  src/routes/                 pages (search, document, documents, admin, setup, login, account, about)
  src/lib/                    logger, session state, helpers
  src/lib/components/         PDF viewer, dialogs, the sections of the administration page
  src/lib/api/                API client and generated types (schema.d.ts)
deploy/
  Dockerfile                  multi-stage image: frontend build, Python venv, runtime
  compose.yaml                postgres, app, worker
  docker-entrypoint.sh        prepares the mounted folders, then drops to the user folianto
  test/                       starts the image with Compose and checks that it works
  config/                     templates: folianto.env, PostgreSQL configuration
packaging/
  nfpm.yaml, build.sh         deb, rpm and Arch Linux packages (bundled Python runtime)
  files/, scripts/            systemd units, man page, configuration, maintainer scripts
  test/                       installation tests in distribution containers
.github/workflows/            CI
```
