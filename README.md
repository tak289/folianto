# Folianto

[![CI](https://github.com/tak289/folianto/actions/workflows/ci.yml/badge.svg)](https://github.com/tak289/folianto/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/tak289/folianto)](https://github.com/tak289/folianto/releases/latest)
[![License: AGPL-3.0-or-later](https://img.shields.io/badge/license-AGPL--3.0--or--later-blue)](LICENSE)
[![Docs](https://img.shields.io/badge/docs-tak289.github.io%2Ffolianto-blue)](https://tak289.github.io/folianto/)
[![Container image](https://img.shields.io/badge/image-ghcr.io%2Ftak289%2Ffolianto-blue?logo=docker)](https://github.com/tak289/folianto/pkgs/container/folianto)
[![OpenSSF Scorecard](https://api.scorecard.dev/projects/github.com/tak289/folianto/badge)](https://scorecard.dev/viewer/?uri=github.com/tak289/folianto)

Folianto is a self-hosted, web-based library server for your documents: manuals, invoices, books,
scientific articles. It indexes PDFs from folders you already have, makes them searchable, and
serves them in the browser with per-library access control.

- **Read-only by design.** Folianto never writes to your document folders. Extracted text is
  stored in PostgreSQL.
- **Libraries.** A library is one or more folders. Groups get read access per library.
- **Full-text search.** Every page is indexed in the language of its document, so a search finds
  word forms ("Waschmaschinen" also finds "Waschmaschine"). Results show a thumbnail of the
  first page and highlighted snippets, and open the document at the matching page.
- **Search by meaning (optional).** With an embedding model of your choice, pages are also
  compared by meaning: "laundry" finds the washing machine manual, across languages.
- **Scans, too.** Pages without a text layer are recognised with Tesseract OCR in the
  background and become searchable like any other document.
- **API first.** Everything the web interface does is available through a versioned HTTP API,
  documented with OpenAPI.
- **Users and groups from LDAP (optional).** Users log in with their directory account; library
  access follows their LDAP groups. Local accounts keep working as a fallback.
- **For AI agents.** An MCP server lets agents search and read your documents, with your
  permissions, through personal access tokens or your own identity provider (OAuth).
- **Light and dark.** The web interface follows the browser's light or dark setting, or a theme
  each user chooses in their account.
- **Easy to run.** Docker Compose, or native packages for Debian, openSUSE and Arch Linux.

> Status: early development. The first version covers setup, users and groups, libraries,
> indexing, search and the document viewer.

The full documentation, including the API reference, is at
<https://tak289.github.io/folianto/>.

## Quick start with Docker Compose

```sh
cp deploy/.env.example deploy/.env    # then set a password in deploy/.env
docker compose -f deploy/compose.yaml up --build
```

Open <http://localhost:8000>.

Document folders are added as **read-only volumes** in `deploy/compose.yaml`; every host folder
Folianto should see must be mapped there. Folianto runs as its own user (id 990), which needs read access to
them; see [read access to document folders](docs/operations.md#read-access-to-document-folders).

Configuration, data and backups live in three folders next to the compose file: `config/`
(Folianto's `folianto.env` and PostgreSQL's settings), `data/` (the database files) and
`backups/`. See [docs/operations.md](docs/operations.md) for the layout, PostgreSQL tuning and
how to move a 0.9.0 installation from the named volume.

## First steps

1. Open the web interface. On the first visit the **setup wizard** asks for the setup code
   and the administrator's user name and password. The server logs the code at start; to see it
   again, run `docker compose exec app folianto setup-code` or, with the packages,
   `sudo folianto setup-code`. The wizard runs only once: afterwards `/setup` leads to the start
   page, and the API refuses another setup (`409 Conflict`).
2. Under **Administration**, add a library: a name and one or more folders (paths as the server
   sees them, e.g. `/libraries/sample` inside the container). The folders are scanned and indexed
   in the background; the About page shows how many documents are still waiting.
3. Create groups and users, and choose which groups may read which library. Administrators can
   read every library.
4. Each user can choose a light or dark colour theme under **Account → Appearance**. The default
   follows the light or dark setting of the browser or system.

The worker rescans all libraries every hour (`FOLIANTO_SCAN_INTERVAL_MINUTES`); **Scan** on the
administration page starts a scan at once. If a folder cannot be read or is suddenly empty (a
network share that is not mounted), its documents stay in the index and the page shows the
problem; a folder emptied on purpose has to be confirmed there.

## Installation from packages

Packages for Debian 13, openSUSE Leap 16.0 and Arch Linux (x86_64) are attached to every
[release](https://github.com/tak289/folianto/releases), or built with `make packages` into `dist/`.
They are self-contained and run as systemd services. The container image is
`ghcr.io/tak289/folianto`. The rpm packages of a release are not signed; check a download as
described in [docs/security.md](docs/security.md#checking-downloads).

```sh
sudo apt install ./folianto_*.deb                              # Debian
sudo zypper install --allow-unsigned-rpm ./folianto-*.rpm      # openSUSE
sudo pacman -U ./folianto-*.pkg.tar.zst                        # Arch Linux
```

For OCR of scans the packages recommend Tesseract with German language data, which apt and
zypper install along with them; on Arch Linux install `tesseract tesseract-data-deu
tesseract-data-eng` yourself. The container image includes it.

Then create the database, set the connection in `/etc/folianto/folianto.env` and start the
services:

```sh
sudo -u postgres createuser --pwprompt folianto
sudo -u postgres createdb --owner folianto folianto
sudoedit /etc/folianto/folianto.env
sudo systemctl enable --now folianto.service folianto-worker.service
```

See `man folianto` and [packaging/README.md](packaging/README.md) for details.

## Folders and backups

Folianto uses the usual Linux folders, natively and in the container: configuration in
`/etc/folianto/folianto.env`, its own data in `/var/lib/folianto` and backups in
`/var/backups/folianto`. Everything else is in PostgreSQL. Under **Administration → Backups**,
administrators make, download and delete backups of the database (`pg_dump`) and can switch on
scheduled backups (daily or weekly, keeping the newest ones); `folianto restore` brings a backup
back. See
[docs/operations.md](docs/operations.md).

## Configuration

Settings are environment variables, or lines in `.env` in the working directory or in
`/etc/folianto/folianto.env` (in this order of precedence):

| Variable | Default | Meaning |
|---|---|---|
| `FOLIANTO_DATABASE_URL` | local `folianto` database | PostgreSQL connection URL; URL-encode special characters in the password (`+` as `%2B`, `/` as `%2F`, `=` as `%3D`) |
| `FOLIANTO_HOST`, `FOLIANTO_PORT` | `127.0.0.1`, `8000` | address of the web server |
| `FOLIANTO_TLS_CERT`, `FOLIANTO_TLS_KEY` | – | serve HTTPS directly with your certificate; new files are loaded within an hour, without a restart |
| `FOLIANTO_TLS_SELF_SIGNED` | `false` | serve HTTPS with a self-signed certificate that Folianto creates and renews. Set the names it is reached by, e.g. `FOLIANTO_TLS_HOSTNAMES=["folianto.lan", "192.168.1.10"]`; otherwise a changed host name also changes the certificate |
| `FOLIANTO_COOKIE_SECURE` | automatic | send the session cookie over HTTPS only, see [docs/security.md](docs/security.md) |
| `FOLIANTO_SETUP_CODE` | random | code for creating the first administrator |
| `FOLIANTO_SESSION_DAYS` | `14` | how long a login stays valid |
| `FOLIANTO_SCAN_INTERVAL_MINUTES` | `60` | rescan interval of the worker (at most hourly) |
| `FOLIANTO_OCR_ENABLED` | `true` | OCR of scans with Tesseract, if installed |
| `FOLIANTO_OCR_LANGUAGES` | `deu+eng` | Tesseract languages (language data must be installed) |
| `FOLIANTO_OCR_TIMEOUT_MINUTES` | `60` | time limit for the OCR of one document |
| `FOLIANTO_PDF_TIMEOUT_SECONDS`, `FOLIANTO_PDF_MEMORY_MB` | `300`, `2048` | limits for reading one PDF file, see [docs/security.md](docs/security.md) |
| `FOLIANTO_EMBEDDING_URL` | – | OpenAI-compatible embeddings endpoint; turns on semantic search |
| `FOLIANTO_EMBEDDING_MODEL`, `FOLIANTO_EMBEDDING_API_KEY` | `bge-m3`, – | embedding model and optional key |
| `FOLIANTO_LOG_LEVEL`, `FOLIANTO_LOG_FORMAT` | `INFO`, `text` | logging; `json` for log collectors |
| `FOLIANTO_LOGIN_MAX_FAILURES`, `FOLIANTO_LOGIN_MAX_FAILURES_PER_ADDRESS` | `10`, `100` | failed logins allowed in 15 minutes, see [docs/security.md](docs/security.md) |
| `FOLIANTO_TRUSTED_PROXIES` | `["127.0.0.1", "::1"]` | reverse proxies whose `X-Forwarded-*` headers are believed |
| `FOLIANTO_PUBLIC_URL` | – | public base URL (used in OAuth metadata) |
| `FOLIANTO_OAUTH_*` | – | external identity provider for agents, see [docs/agents.md](docs/agents.md) |
| `FOLIANTO_LDAP_*` | – | login with LDAP accounts and groups, see [docs/ldap.md](docs/ldap.md) |
| `FOLIANTO_MCP_RATE_LIMIT_PER_MINUTE` | `120` | MCP requests per user and minute |
| `FOLIANTO_CONFIG_FILE` | `/etc/folianto/folianto.env` | configuration file |
| `FOLIANTO_DATA_DIR` | `/var/lib/folianto` (systemd state directory) | Folianto's own files |
| `FOLIANTO_BACKUP_DIR` | `/var/backups/folianto` | backups of the database |
| `FOLIANTO_PG_DUMP`, `FOLIANTO_PG_RESTORE` | `pg_dump`, `pg_restore` | PostgreSQL client programs for backups |

For troubleshooting in the browser, open any page with `?debug=1` (or use the switch on the
**About** page). The About page lists the recent log messages and copies them as a report.

### Semantic search

Search by meaning needs an embedding model behind an OpenAI-compatible `/v1/embeddings`
endpoint (Ollama, llama.cpp, Text Embeddings Inference, …) and the PostgreSQL extension
[pgvector](https://github.com/pgvector/pgvector). The Docker Compose stack uses a PostgreSQL
image with pgvector; for packages, install it (Debian `postgresql-17-pgvector`, openSUSE
`postgresql17-pgvector`, Arch Linux `pgvector`) and enable it once:

```sh
sudo -u postgres psql -d folianto -c 'CREATE EXTENSION vector'
ollama pull bge-m3            # a multilingual model, for example
```

Then set `FOLIANTO_EMBEDDING_URL=http://localhost:11434/v1` and restart Folianto. The worker
computes the embeddings of all pages in the background; until then, and whenever the model
is unreachable, search uses full text only. Results then combine both rankings; the API's and
MCP tool's `mode` parameter selects `text`, `semantic` or `hybrid`. Searches
by meaning end after the best 200 pages (combined: of each kind); a search by words has no
limit. Changing the model recomputes all embeddings.

## API

The HTTP API is the primary interface; the web interface uses nothing else.

| URL | Contents |
|---|---|
| `/api/v1/...` | API, version 1 |
| `/api/docs` | interactive documentation (Swagger UI) |
| `/api/openapi.json` | OpenAPI 3.1 schema, e.g. for client generators |

## Connecting AI agents

Folianto is an MCP server at `/mcp`. Create a token under **Account → Access tokens for
agents**, then, for example in Claude Code:

```sh
claude mcp add --transport http folianto http://folianto.example.org:8000/mcp \
  --header "Authorization: Bearer fol_…"
```

Agents get tools to list libraries, search, read pages and look into a document's table of
contents. Instead of tokens, users can log in through an external identity provider (Authentik,
Keycloak, …), also with Google or Microsoft accounts brokered there. See
[docs/agents.md](docs/agents.md) for all clients, stdio, OAuth setup and
reverse proxies.

## Local development

Requirements: Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node.js 22+ with npm,
PostgreSQL 16+ (or just the `postgres` service from the compose file).

```sh
make install                                      # backend and frontend dependencies
cp deploy/.env.example deploy/.env
docker compose -f deploy/compose.yaml up -d postgres
export FOLIANTO_DATABASE_URL=postgresql+psycopg://folianto:change-me@localhost:5432/folianto
cd backend && uv run folianto migrate && cd ..
make dev                                          # API on :8000, frontend on :5173
```

Other targets: `make test`, `make coverage`, `make lint`, `make build`, `make api-types`,
`make packages`, `make test-packages`, `make up`, `make down`. Run `make help` for the full list.
Tests that need a database are described in [CONTRIBUTING.md](CONTRIBUTING.md).

## Repository layout

| Path | Contents |
|---|---|
| `backend/` | Python package `folianto`: API (FastAPI), database, jobs, document processing |
| `frontend/` | Web interface (SvelteKit, TypeScript), built to static files |
| `deploy/` | Dockerfile and Docker Compose setup, with the `config/` templates |
| `packaging/` | deb, rpm and Arch Linux packages, with container-based installation tests |
| `docs/` | Architecture and design notes |

See [docs/architecture.md](docs/architecture.md) for how the parts fit together.

## Future

- Language detection per page for multilingual documents.
- Office documents in addition to PDFs.
- Tag-based libraries.
- Once the repository is public: coverage badge and trends (Codecov), OpenSSF Scorecard badge,
  documentation site on GitHub Pages, CodeQL code scanning and secret scanning with push
  protection (the workflows are in place and skip themselves while the repository is private).
- An MCP tool that returns page images, so agents can look at scans and drawings.
- Packages for Ubuntu and RHEL-compatible distributions.
- An Ansible role for deploying Folianto, in its own repository, following the conventions of
  the widely used community roles by Jeff Geerling: documented variables in `defaults/main.yml`,
  Galaxy metadata, Molecule tests and CI.
- A contact address for the Code of Conduct.

## Contributing

Contributions are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) and our
[Code of Conduct](CODE_OF_CONDUCT.md) first. Changes are listed in [CHANGELOG.md](CHANGELOG.md).

## License

Folianto is free software under the [GNU Affero General Public License v3.0 or later](LICENSE).
