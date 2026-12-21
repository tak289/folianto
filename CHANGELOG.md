# Changelog

All notable changes to this project are documented in this file. It is written by
[release-please](https://github.com/googleapis/release-please) from the
[Conventional Commits](https://www.conventionalcommits.org/) on `main` when a release is
prepared, and the project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.13.0](https://github.com/tak289/folianto/compare/v0.12.0...v0.13.0) (2026-12-21)


### Features

* close the setup wizard once setup is complete ([#23](https://github.com/tak289/folianto/issues/23)) ([2ab06fa](https://github.com/tak289/folianto/commit/2ab06fa65d849184a1acc378d8813af3b7e61b4a)), refs [#22](https://github.com/tak289/folianto/issues/22)

## [0.12.0](https://github.com/tak289/folianto/compare/v0.11.1...v0.12.0) (2026-12-21)


### Features

* light and dark theme, readable form fields in Firefox ([#20](https://github.com/tak289/folianto/issues/20)) ([a5406c9](https://github.com/tak289/folianto/commit/a5406c9c41bd53fada741540679675ada7d9edda))

## [0.11.1](https://github.com/tak289/folianto/compare/v0.11.0...v0.11.1) (2026-12-21)


### Build and Packaging

* **packaging:** pass rpmlint on openSUSE for the OBS package ([#17](https://github.com/tak289/folianto/issues/17)) ([73fcc3e](https://github.com/tak289/folianto/commit/73fcc3efe64deaaed57db3189bdd640ac67477bd))

## [0.11.0](https://github.com/tak289/folianto/compare/v0.10.1...v0.11.0) (2026-12-21)


### Features

* log in with LDAP accounts and follow their LDAP groups ([#14](https://github.com/tak289/folianto/issues/14)) ([d0bbb71](https://github.com/tak289/folianto/commit/d0bbb71d7811f1d0830a57e8cc39ca2b40d55166))


### Build and Packaging

* **packaging:** read the OBS package version from the obs_scm metadata ([#15](https://github.com/tak289/folianto/issues/15)) ([1f32c19](https://github.com/tak289/folianto/commit/1f32c19533995545501e3c35fd8ee7bac4de671a))

## [0.10.1](https://github.com/tak289/folianto/compare/v0.10.0...v0.10.1) (2026-12-21)


### Bug Fixes

* **backend:** accept URL-encoded database passwords in folianto migrate ([#12](https://github.com/tak289/folianto/issues/12)) ([d052629](https://github.com/tak289/folianto/commit/d0526290a02485b8b474bc2fbb10a3e0cbbb1349))

## [0.10.0](https://github.com/tak289/folianto/compare/v0.9.0...v0.10.0) (2026-12-21)


### ⚠ BREAKING CHANGES

* **deploy:** the database files of the compose stack moved from the named volume postgres-data to data/postgres; docs/operations.md shows how to move them. Folianto's settings moved from deploy/.env to deploy/config/folianto/folianto.env.

### Features

* **backend:** back up the database and read /etc/folianto/folianto.env ([d24bcf6](https://github.com/tak289/folianto/commit/d24bcf6ce20a656a550bb4eeeaf2065772d036b2))
* **deploy:** keep configuration, data and backups in their own folders ([136aee1](https://github.com/tak289/folianto/commit/136aee1c51f63224f9d4115d4ed49062e46782f7))
* **frontend:** manage backups and their schedule on the administration page ([fbec2ed](https://github.com/tak289/folianto/commit/fbec2ed2fae9ac78c5b6922f7b113eeda6ec73cb))


### Documentation

* add release, docs, image and Scorecard badges and link the documentation site ([#10](https://github.com/tak289/folianto/issues/10)) ([3cb5769](https://github.com/tak289/folianto/commit/3cb5769dadfd5ab982c56c56e3b252d1090fae02))
* **security:** report vulnerabilities through private vulnerability reporting ([#8](https://github.com/tak289/folianto/issues/8)) ([aaa243d](https://github.com/tak289/folianto/commit/aaa243d1c472817168c159dd706161fedfae9337))


### Build and Packaging

* **packaging:** update the OBS package automatically for each release ([d5bf5d2](https://github.com/tak289/folianto/commit/d5bf5d2c58c89434f796ec63496032a69c6f188c))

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
