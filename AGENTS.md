# AGENTS.md

Instructions for automated contributors (bots, scripts, coding tools) working on this repository.

Follow [CONTRIBUTING.md](CONTRIBUTING.md) in full. It applies to every change, whoever or
whatever writes it. In particular:

- Write the test first; every function needs a unit test. Keep coverage at or above the threshold.
- API first: put logic in the backend and expose it under `/api/v1`; keep the frontend thin.
- Never write to library folders. Documents are read-only; derived data goes into the database.
- Commit messages follow Conventional Commits and carry a `Signed-off-by` line (`git commit -s`).
- Do not add dependencies without checking the dependency policy (licence, maintenance).
- No AI attribution anywhere: no `Co-Authored-By` or session trailers naming a tool or model, and
  no "Generated with" lines or footers in commits, pull requests, issues or comments.
- Act on GitHub (push, open or merge pull requests, comment, open or close issues) only with the
  maintainer's explicit permission.
- Log through the logging modules (`logging` in the backend, `#lib/logger.ts` in the frontend);
  never `print()` or `console.*`.

## Key commands

| Task | Command |
|---|---|
| Install dependencies | `make install` |
| Run all tests | `make test` (database tests need `FOLIANTO_TEST_DATABASE_URL`, see CONTRIBUTING.md) |
| Tests with coverage reports | `make coverage` |
| End-to-end smoke test (browser) | `make e2e` |
| Documentation site (MkDocs) | `make docs` |
| Lint, format check, type check | `make lint` |
| Format code | `make format` |
| Regenerate API types for the frontend | `make api-types` |
| Build frontend and backend | `make build` |
| Build / test deb, rpm, Arch packages | `make packages` / `make test-packages` |
| Start / stop Docker Compose stack | `make up` / `make down` |

Run `make lint test` before every commit; both must pass.
