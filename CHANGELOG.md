# Changelog

All notable changes to this project are documented in this file. It is written by
[release-please](https://github.com/googleapis/release-please) from the
[Conventional Commits](https://www.conventionalcommits.org/) on `main` when a release is
prepared, and the project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.14.1](https://github.com/tak289/folianto/compare/v0.14.0...v0.14.1) (2027-01-02)


### Build and Packaging

* **packaging:** update the AUR package to 0.14.0 ([8e487f7](https://github.com/tak289/folianto/commit/8e487f7bdaaf0c3324c858445f6b8fea0f5dd4ae))

## [0.14.0](https://github.com/tak289/folianto/compare/v0.13.0...v0.14.0) (2027-01-02)


### ⚠ BREAKING CHANGES

* **backend:** GET /api/v1/info answers 401 without a login and no longer contains setup_required; use GET /api/v1/setup.
* **backend:** FOLIANTO_OAUTH_AUDIENCE is required with FOLIANTO_OAUTH_ISSUER.
* POST /api/v1/setup needs setup_code. The compose stack is reachable from other machines only with FOLIANTO_PUBLISH_ADDRESS=0.0.0.0.
* **backend:** local accounts and administrators that are used with OAuth tokens need the new switch "OAuth login". Tokens need a sub claim.

### Features

* **backend:** filter searches by language and tell outages from mistakes ([2e0d6df](https://github.com/tak289/folianto/commit/2e0d6df1856d708a0fc159416999c1751b4d0e9f))
* **backend:** renew and load certificates without a restart ([3f79c65](https://github.com/tak289/folianto/commit/3f79c650cb8562ba26bd240513c48f053679cf78))
* **backend:** send security headers with every response ([f732bb4](https://github.com/tak289/folianto/commit/f732bb48b46d7d14abffe4951a18f4806ab8ddbb)), refs [#39](https://github.com/tak289/folianto/issues/39)
* filter documents by status and text, and try failed ones again ([415c961](https://github.com/tak289/folianto/commit/415c961019220e450bfaf00fe666c8743236947b))
* **frontend:** fit all pages to phones ([f67d73b](https://github.com/tak289/folianto/commit/f67d73b968991b99a9a49f3d1b22929da8be924d)), refs [#49](https://github.com/tak289/folianto/issues/49)
* **frontend:** reset passwords in a dialog with hidden fields ([050f97c](https://github.com/tak289/folianto/commit/050f97c51c8f14b67146d0b40e34bebbe2373739)), refs [#44](https://github.com/tak289/folianto/issues/44)
* more books in the demo ([e3509d8](https://github.com/tak289/folianto/commit/e3509d8b74207e4e718009e0b139c1465d92c65e)), refs [#48](https://github.com/tak289/folianto/issues/48)
* protect the first setup and secure the session cookie by default ([c1391e5](https://github.com/tak289/folianto/commit/c1391e5c18668fffcc4d97591cb442881395b950)), refs [#35](https://github.com/tak289/folianto/issues/35)
* public demo on GitHub Pages ([5c37fb0](https://github.com/tak289/folianto/commit/5c37fb0dfe92e7a54fa5dbe17c30a72ff50396c0)), refs [#48](https://github.com/tak289/folianto/issues/48)


### Bug Fixes

* **backend:** answer 409 when two changes conflict ([810fab3](https://github.com/tak289/folianto/commit/810fab3065140a0738f60a4075a3c73a71356fbc))
* **backend:** clean up interrupted backups and keep new ones private ([20a8c02](https://github.com/tak289/folianto/commit/20a8c0249f7a4a00118e6beea1e75a12d2dac671))
* **backend:** do not hang when a restore is stopped ([db75f5f](https://github.com/tak289/folianto/commit/db75f5f5d85e00f938ce31bea14d53bacc423fcb))
* **backend:** keep documents when their folder is not available ([28728d9](https://github.com/tak289/folianto/commit/28728d9bc91d41c7212f5f34952ab9982595777c))
* **backend:** keep OCR from blocking other jobs and overwriting new text ([a6d4e5b](https://github.com/tak289/folianto/commit/a6d4e5be82d127673d2aec5caa4322b2cd2b3426))
* **backend:** keep problems of one LDAP user from affecting the others ([d9f98c1](https://github.com/tak289/folianto/commit/d9f98c16cd16a0e6216684c38ee23a23ebb160e5))
* **backend:** let agents read all of a long page ([7bdb91e](https://github.com/tak289/folianto/commit/7bdb91e3350a97738f0199dbc14ae77872456042))
* **backend:** limit failed logins and keep the server responsive ([4cf2211](https://github.com/tak289/folianto/commit/4cf2211bc4cb34d1d4f307f37e60015ea0112503)), refs [#32](https://github.com/tak289/folianto/issues/32) [#38](https://github.com/tak289/folianto/issues/38)
* **backend:** link OAuth logins by subject, not only by user name ([3d7709d](https://github.com/tak289/folianto/commit/3d7709d3c3eb649426af3646d70c89675f53aebe)), refs [#42](https://github.com/tak289/folianto/issues/42)
* **backend:** read PDF files in a separate process with limits ([24d4e5d](https://github.com/tak289/folianto/commit/24d4e5d9f8456aeb4ef818daf051e48a958b9709)), refs [#31](https://github.com/tak289/folianto/issues/31)
* **backend:** record documents that cannot be stored instead of retrying forever ([2a7da50](https://github.com/tak289/folianto/commit/2a7da50adc6ed3153d22bf052c6058eb7b7bce30))
* **backend:** refuse LDAP passwords with NUL characters ([93b9965](https://github.com/tak289/folianto/commit/93b99659131abb85859e73712d8ffbbf196fe94b)), refs [#33](https://github.com/tak289/folianto/issues/33)
* **backend:** release the database connection before sending a file ([6384320](https://github.com/tak289/folianto/commit/638432059b9f0fd717232d2ca8d7918619e9217e))
* **backend:** remove finished jobs from the queue ([9d62983](https://github.com/tak289/folianto/commit/9d6298327e4b53d917871aca09b2d23ac67274b0))
* **backend:** require the OAuth audience and limit key requests ([a4d158a](https://github.com/tak289/folianto/commit/a4d158a83ddea2cc884f21832b36788bd557aed3)), refs [#36](https://github.com/tak289/folianto/issues/36) [#41](https://github.com/tak289/folianto/issues/41)
* **backend:** restore backups of older versions and with semantic search ([72f7e63](https://github.com/tak289/folianto/commit/72f7e63ebc8e2d9711846d66533abc87326000da))
* **backend:** revoke access tokens with the password and on disabling ([22f03b7](https://github.com/tak289/folianto/commit/22f03b71d1df642fa110c32a0abbc15c362a497a)), refs [#34](https://github.com/tak289/folianto/issues/34) [#40](https://github.com/tak289/folianto/issues/40)
* **backend:** scan libraries with badly encoded file names ([e3d9f36](https://github.com/tak289/folianto/commit/e3d9f369bf5e3e2a65ecf7a4dc758ffb55b39408))
* **backend:** show version and document counts only after login ([779fa5b](https://github.com/tak289/folianto/commit/779fa5bb70ee8207897d42b8a83f9073dba02334)), refs [#43](https://github.com/tak289/folianto/issues/43)
* **backend:** start with embedding models of more than 2000 dimensions ([aac9ab4](https://github.com/tak289/folianto/commit/aac9ab427b6a491247ebe123e54646dec5b78523))
* **backend:** store page embeddings in steps and skip texts the model rejects ([5e41adf](https://github.com/tak289/folianto/commit/5e41adfbc291c37fb0f5bb14846bf395c9b92897))
* **deploy:** accept any characters in the database password ([5fad1ae](https://github.com/tak289/folianto/commit/5fad1ae6cee7ed3c8ea1bee6c7c24882e2afb7e8))
* **deploy:** check the health of the container with TLS and other ports ([6106efd](https://github.com/tak289/folianto/commit/6106efdca849a159b50fb2fd043a9c7df8f18050))
* **frontend:** copy the debug report without access to the clipboard ([5005ddd](https://github.com/tak289/folianto/commit/5005ddd7741b44c0c939968c7e7430b6306c43de))
* **frontend:** go to the login page when the session has ended ([7b54274](https://github.com/tak289/folianto/commit/7b54274e81336dc2138af6cd7e6caf0d44ab031a))
* **frontend:** name the viewer's buttons and keep the library when going back ([c5b350f](https://github.com/tak289/folianto/commit/c5b350f59ae2a22f004728b6058db44850488c50))
* **frontend:** show scanned pages stored as JBIG2 or JPEG 2000 ([5f52849](https://github.com/tak289/folianto/commit/5f52849df0fef419c2cac0f0ba8a4700a2029860))
* keep the order of results when more of them are loaded ([4c1231f](https://github.com/tak289/folianto/commit/4c1231fa6a740cb9d5cbd67e54b2195fec848f95))
* **packaging:** restart the services when the Arch Linux package is upgraded ([b207cb6](https://github.com/tak289/folianto/commit/b207cb6f0f9d92d890948905c3d2c0330f3c2d21))


### Performance

* **backend:** load a user without all members of their groups ([20bc868](https://github.com/tak289/folianto/commit/20bc868a6b3615e20f399847b15b584bba149df0))
* **backend:** use the index for semantic search in large collections ([b2243f1](https://github.com/tak289/folianto/commit/b2243f1a4f0aa427028ae9bcdbd0152e98a3eb69))
* **backend:** use the indexes for full-text search ([bd541ee](https://github.com/tak289/folianto/commit/bd541eefc691b925458534ced22f222474e50581))


### Documentation

* bring the plans, modules and commands up to date ([bf19bd2](https://github.com/tak289/folianto/commit/bf19bd25b25db33399f8cab08ccb43bb2356f09c))
* describe the new folders ([1b2fc9c](https://github.com/tak289/folianto/commit/1b2fc9c2851d2c3e1ab5392575e742471fa574a3))


### Build and Packaging

* **frontend:** bump minimatch from 11.0.13 to 11.0.31 in /frontend ([#29](https://github.com/tak289/folianto/issues/29)) ([26eee7d](https://github.com/tak289/folianto/commit/26eee7d1748d658006a9108dd3e27e18027fc3bc))
* **packaging:** keep a working interpreter when strip damages it ([c36344c](https://github.com/tak289/folianto/commit/c36344c36b3a24183795809040bc634129800225))
* **packaging:** leave no bytecode in the packages ([8d1c30b](https://github.com/tak289/folianto/commit/8d1c30b90dd92692a955d5a5fd749c709a9127a2))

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
