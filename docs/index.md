# Folianto

Folianto is a self-hosted, web-based library server for your documents: manuals, invoices,
books, scientific articles. It indexes PDFs from folders you already have, makes them
searchable, and serves them in the browser with per-library access control.

- **Read-only by design.** Folianto never writes to your document folders. Extracted text is
  stored in PostgreSQL.
- **Libraries.** A library is one or more folders. Groups get read access per library.
- **Full-text search.** Every page is indexed in the language of its document, so a search
  finds word forms. Results show a thumbnail of the first page and highlighted snippets, and
  open the document at the matching page.
- **Light and dark.** The web interface follows the browser's light or dark setting, or a
  theme each user chooses under **Account → Appearance**.
- **API first.** Everything the web interface does is available through a versioned HTTP API;
  see the [API reference](api.md).
- **For AI agents.** An MCP server lets agents search and read your documents with your
  permissions; see [Connecting agents](agents.md).

**[Try the demo](about-the-demo.md)** in your browser, without installing anything.

## Getting started

Installation with Docker Compose or the Debian, openSUSE and Arch Linux packages, first steps
and configuration are described in the
[README](https://github.com/tak289/folianto#readme). The packages are documented in
[packaging/README.md](https://github.com/tak289/folianto/blob/main/packaging/README.md).
Where Folianto keeps its configuration and data, how to tune PostgreSQL and how backups work is
described in [Folders, configuration and backups](operations.md).

## Contributing

See [CONTRIBUTING.md](https://github.com/tak289/folianto/blob/main/CONTRIBUTING.md) and the
[issues](https://github.com/tak289/folianto/issues).
