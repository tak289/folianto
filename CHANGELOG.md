# Changelog

All notable changes to this project are documented in this file. It is written by
[release-please](https://github.com/googleapis/release-please) from the
[Conventional Commits](https://www.conventionalcommits.org/) on `main` when a release is
prepared, and the project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## 0.9.0 (2026-12-21)

First public release.

### Features

* Libraries of read-only folders with users and groups, scanned for PDF documents
* Language-aware full-text search with highlighted snippets, and search by meaning with
  pgvector and an embedding model
* Text recognition (Tesseract OCR) for scanned documents without a text layer
* Web interface: search, document list with thumbnails, PDF viewer, setup and administration
* Readable titles from the file name when the PDF title is meaningless
* MCP server for AI agents, personal access tokens and external OAuth 2.1 identity providers
* HTTPS with your own or a self-signed certificate
* Packages for Debian, openSUSE and Arch Linux, a container image and a
  Docker Compose setup
