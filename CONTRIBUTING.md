# Contributing to Folianto

Thank you for helping. This guide explains how we work. It applies to every contribution:
code, documentation, tests and packaging.

By participating you agree to follow our [Code of Conduct](CODE_OF_CONDUCT.md).

## Before you start

- **Bugs:** open an issue with the **Bug report** form.
- **Features:** open an issue with the **Feature request** form to discuss the idea before
  writing code, so effort is not wasted.
- **Security problems:** do not open an issue; report them privately as described in
  [SECURITY.md](SECURITY.md).
- Small fixes (typos, obvious bugs) can go straight to a pull request.

## Development setup

Requirements: Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node.js 22+ with npm, Docker
or Podman (for PostgreSQL and the full stack), GNU Make.

```sh
make install     # backend (uv sync) and frontend (npm ci) dependencies
make test        # all tests
make coverage    # all tests with coverage reports
make lint        # linters, format checks, type checks
make dev         # dev servers (see README for the database)
```

Changes to `packaging/` must pass `make packages test-packages` (needs nFPM and podman or Docker;
see [packaging/README.md](packaging/README.md)). Changes to `deploy/` must pass `make test-image`,
which starts the Docker Compose stack with HTTP and with HTTPS. Shell scripts must pass
`make lint-shell`.

Tests that use the `db`, `client` or `admin_client` fixtures need PostgreSQL. Point
`FOLIANTO_TEST_DATABASE_URL` at an **empty database reserved for tests** (the tests drop and
recreate its schema); without it those tests are skipped:

```sh
export FOLIANTO_TEST_DATABASE_URL=postgresql+psycopg://folianto:folianto@localhost:5432/folianto_test
```

The semantic search tests also need the pgvector extension on that server (the `postgres`
service of the compose file and CI have it) and a user allowed to create it; otherwise they
are skipped. They use a fake embedding model, so no model server is needed. The OCR tests that
run Tesseract are skipped when it is not installed. The LDAP tests start their own OpenLDAP
server on free local ports and are skipped when `slapd` is not installed (Debian and Ubuntu:
`slapd`, Arch Linux: `openldap`, Fedora: `openldap-servers`). On Ubuntu, AppArmor confines
slapd to its system folders; unload its profile for the tests with
`sudo apparmor_parser -R /etc/apparmor.d/usr.sbin.slapd`.

The tests in `backend/tests/test_public_manuals.py` check real-world PDFs: public manuals
downloaded from their publishers' own websites (never commit PDFs, and never use your own
documents in tests). Point `FOLIANTO_TEST_MANUALS` at a folder for them; missing files are
downloaded there and checked against their SHA-256. Without it those tests are skipped:

```sh
export FOLIANTO_TEST_MANUALS=~/.cache/folianto-manuals
```

The documentation site is built from `docs/` with MkDocs Material (`make docs`, output in
`site/`); `docs/api.md` embeds the API reference generated from the OpenAPI schema. Pages listed
in `mkdocs.yml` under `nav` appear on the site.

The public demo on GitHub Pages is built with `make demo` and tested with `make test-demo`; see
[docs/about-the-demo.md](docs/about-the-demo.md). Changes of the API that the web interface uses
have to be made in `frontend/src/demo/demo-api.ts` as well. Use only texts for its documents that
are free of copyright in Germany and the United States, and list them in `demo/SOURCES.md`.

The end-to-end smoke test (`make e2e`, Playwright) builds the frontend, starts server and
worker on port 8765 against `E2E_DATABASE_URL` (default
`postgresql+psycopg://folianto:folianto@localhost:5432/folianto_e2e`), and walks through setup,
a library, search and the document viewer in Chromium. The database name must end in `_e2e`;
it is emptied on every run. Install the browser once with `npx playwright install chromium`.

Coverage reports are written to `backend/htmlcov/` and `backend/coverage.xml` (pytest-cov) and
to `frontend/coverage/` (Vitest, V8 provider: HTML, lcov and a JSON summary). CI adds both
summaries to the job page, keeps the reports as artifacts and uploads them to Codecov when a
`CODECOV_TOKEN` secret is configured.

## Principles

### Test-driven development

- Write a failing test first, then the code that makes it pass, then refactor.
- **Every function and method gets a unit test**, including error paths.
- Unit tests must not need a network or files outside a temporary directory. Tests that need
  PostgreSQL use the database fixtures from `backend/tests/conftest.py`.
- Backend line and branch coverage must stay at or above 90 % (checked by `make coverage` and
  CI, with a test database). New code should be fully covered.
- A bug fix starts with a test that reproduces the bug.

### API first

- Business logic lives in the backend. Every feature is available through the HTTP API before it
  appears in the web interface.
- Routes are versioned (`/api/v1/...`). Breaking changes require a new version.
- Request and response bodies are pydantic models, so the OpenAPI schema stays accurate.
- After changing the API run `make api-types` and commit the regenerated
  `frontend/src/lib/api/schema.d.ts`.
- The frontend only does what belongs in the browser (presentation, interaction, client-only
  libraries such as a PDF viewer).

### Documents are read-only

Folianto must never modify, move or delete files in library folders. Open files for reading only.
Store everything derived from a document (text, OCR results, thumbnails, metadata) in the
database or the application's own data directory.

## Code style

Formatting is automatic; do not argue with the formatter.

### Python (backend)

- Python 3.12+, formatted and linted with **ruff** (`make format`, `make lint`).
- Type hints everywhere; **mypy strict** must pass.
- Async for I/O-bound code in the API; keep CPU-heavy work (OCR, parsing) in worker jobs.
- Docstrings for public modules, classes and functions; explain *why*, not *what*.
- Configuration only through `folianto.config.Settings` (environment variables `FOLIANTO_*`).
- Database schema changes only through Alembic migrations (`uv run alembic revision -m "..."`).
- Raise specific exceptions; never silence errors with a bare `except`.

### TypeScript and Svelte (frontend)

- TypeScript in strict mode; no `any` without a comment explaining why.
- Formatted with **Prettier**, linted with **ESLint**, type-checked with `svelte-check`.
- Use the generated API types from `#lib/api/schema.d.ts`; do not hand-write response types.
- Unit tests with **Vitest** next to the code (`*.test.ts`).

### Logging

- Never use `print()` (backend) or `console.*` (frontend) for messages; ruff (`T20`) and ESLint
  (`no-console`) reject them.
- Backend: `log = logging.getLogger(__name__)`. Pass values as fields, not in the message:
  `log.info("document indexed", extra={"document": doc.id, "pages": n})`. The level is set with
  `FOLIANTO_LOG_LEVEL`, the format (`text` or `json`) with `FOLIANTO_LOG_FORMAT`.
- Frontend: `const log = getLogger('search')` from `#lib/logger.ts`. Debug messages are recorded
  only with debugging switched on (`?debug=1`, or the switch on the About page); the About page
  shows the recent entries and can copy them as a report.

### General

- Small, focused functions and modules. Prefer clarity over cleverness.
- No secrets, credentials or personal data in code, tests, fixtures or commit history.
- Keep `README.md`, `docs/` and `AGENTS.md` up to date when behaviour or workflow changes.
- Describe what exists. Ideas and plans go into the "Future" section of the README, not into code
  comments or other documentation.
- `CHANGELOG.md` is generated from the commit messages when a release is prepared, so write
  commit subjects that make sense to users. Do not edit it by hand.
- User-facing text in English; the interface will be translatable, so do not concatenate
  translated fragments.

## Dependencies

- Prefer the standard library. Add a dependency only when it saves real effort.
- Dependencies must be **actively maintained** (recent releases, responsive issue tracker, more
  than one maintainer or a healthy user base).
- Licences must be **compatible with AGPL-3.0-or-later**: MIT, BSD, Apache-2.0, ISC, MPL-2.0,
  LGPL, GPL-3.0(-or-later), AGPL-3.0. **GPL-2.0-only is not compatible** and is not accepted.
  Name the licence in the pull request when you add a dependency.
- Lock files (`backend/uv.lock`, `frontend/package-lock.json`) are committed and updated together
  with the manifest.

## Commits

We use [Conventional Commits](https://www.conventionalcommits.org/):

```
<type>(<optional scope>): <summary in imperative mood, max. 72 characters>

<optional body: what and why>

Refs: #123
Signed-off-by: Your Name <you@example.org>
```

Types: `feat`, `fix`, `docs`, `test`, `refactor`, `perf`, `build`, `ci`, `chore`.
Scopes: `backend`, `frontend`, `deploy`, `packaging`, `docs`. Mark breaking changes with `!`
(`feat(api)!: ...`) and a `BREAKING CHANGE:` footer.

Every change has a GitHub issue. Reference it in a footer: `Refs: #123`, or `Closes #123` when
the commit completes it. The ticket number does not go into the subject, which must stay a
Conventional Commit.

### Developer Certificate of Origin

Every commit must be signed off (`git commit -s`). The sign-off certifies that you wrote the
change or otherwise have the right to submit it under the project's licence, as described in the
[Developer Certificate of Origin](https://developercertificate.org/).

## Pull requests

1. Fork the repository and create a branch from `main` (`feat/library-scanner`, `fix/123-login`).
2. Write tests and code; keep each pull request focused on one change.
3. Run `make lint test` locally; both must pass.
4. Update documentation and, for API changes, the generated types.
5. Open the pull request with a clear description: what, why, how it was tested, and any new
   dependencies with their licences.
6. CI must be green. At least one maintainer review is required before merging.
7. Address review comments with new commits; maintainers squash or rebase when merging.

## Releases

[release-please](https://github.com/googleapis/release-please) keeps a release pull request open
on `main` with the next version (from the commit types: `feat` raises the minor version, `fix`
the patch version; the first release was 0.9.0) and the changelog. Merging it tags the release;
the release workflow then builds and tests the packages, attaches them to the GitHub release
with `SHA256SUMS`, signs their build provenance and pushes the container image to
`ghcr.io/tak289/folianto`. The version lives in `backend/src/folianto/_version.py` and
`frontend/package.json`; release-please updates both.

## Licence

By contributing you agree that your contributions are licensed under the
[GNU Affero General Public License v3.0 or later](LICENSE).
