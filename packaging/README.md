# Packaging

Native packages for Debian, openSUSE and Arch Linux, built with [nFPM](https://nfpm.goreleaser.com/)
from one configuration.

| Distribution | Format | Tested on | Lint |
|---|---|---|---|
| Debian | `.deb` | Debian 13 | lintian |
| openSUSE | `.rpm` | openSUSE Leap 16.0 | rpmlint |
| Arch Linux | `.pkg.tar.zst` | Arch Linux (rolling) | namcap |

## Building

Requirements: [uv](https://docs.astral.sh/uv/), Node.js with npm, [nFPM](https://nfpm.goreleaser.com/install/).

```sh
make packages              # or: packaging/build.sh [deb] [rpm] [archlinux]
```

The packages are written to `dist/`. The version comes from `backend/src/folianto/_version.py`.
Settings via environment variables:

| Variable | Default |
|---|---|
| `FOLIANTO_RELEASE` | `1` (package release, `-1` in `0.1.0-1`) |
| `FOLIANTO_MAINTAINER` | maintainer field of the packages |
| `FOLIANTO_HOMEPAGE` | project URL |
| `PYTHON_VERSION` | `3.13` (bundled Python runtime) |
| `OUT` | `dist/` |

CI builds and tests the packages for pull requests that touch packaging; for every release they
are attached to the GitHub release (see [CONTRIBUTING.md](../CONTRIBUTING.md#releases)).

## Testing

```sh
make test-packages         # or: packaging/test/run.sh [debian] [opensuse] [arch]
```

For each distribution a fresh container installs the package, checks files, user and
permissions, verifies the systemd units (where `systemd-analyze` is available), runs migrations,
the web server and the job worker against a PostgreSQL container, lints the package with the
distribution's tool and removes it again. Uses podman; set `CONTAINER_ENGINE=docker` for Docker.

## Distribution channels

Besides the packages attached to each GitHub release, the repository contains the recipes for
two channels where users get updates through their package manager. Nothing is published yet.

Both repackage the release's file tree `folianto-VERSION-linux-x86_64.tar.gz`
(`packaging/build.sh tarball`), because their build systems cannot download the bundled
runtime and dependencies.

### AUR (Arch Linux)

`aur/` holds the `folianto-bin` package (`PKGBUILD`, `folianto.install`, `.SRCINFO`). To publish
a release, in a clone of `ssh://aur@aur.archlinux.org/folianto-bin.git`:

```sh
cp packaging/aur/PKGBUILD packaging/aur/folianto.install .   # set pkgver, pkgrel=1
updpkgsums && makepkg --printsrcinfo > .SRCINFO
namcap PKGBUILD && makepkg -f && git commit -am "Update to VERSION" && git push
```

### openSUSE Build Service

`obs/` holds an OBS package that builds rpm packages (`folianto.spec`, for openSUSE and Fedora
targets) and deb packages (`folianto.dsc` and `debian.*`, for Debian and Ubuntu targets) and
publishes them as signed repositories. `_service` downloads the release's file tree. Set up once
with `osc meta prj` / `osc meta pkg` (project `home:<user>:folianto`), check in the files of `obs/`,
and for each release update the version in `_service`, `folianto.spec`, `folianto.dsc` and
`debian.changelog`.

The spec and the Debian files are tested with `rpmbuild` (openSUSE Leap 16.0) and
`dpkg-buildpackage` (Debian 13); the AUR package with `makepkg` and `namcap`.

## Package layout

| Path | Contents |
|---|---|
| `/usr/bin/folianto` | command-line entry point |
| `/usr/lib/folianto/python/` | bundled Python runtime with Folianto and its dependencies |
| `/usr/share/folianto/static/` | web interface |
| `/etc/folianto/folianto.env` | configuration (root only, mode 0600; kept on upgrade) |
| `/usr/lib/systemd/system/folianto.service` | web server (runs `folianto migrate` before start) |
| `/usr/lib/systemd/system/folianto-worker.service` | background job worker |
| `/usr/lib/sysusers.d/folianto.conf` | system user `folianto` |
| `/usr/lib/tmpfiles.d/folianto.conf` | state directory `/var/lib/folianto`, backup directory `/var/backups/folianto` |
| `/usr/share/man/man1/folianto.1.gz` | manual page |
| `/usr/share/doc/folianto/` | README, third-party licenses, changelog (deb: `copyright`) |
| `/usr/share/licenses/folianto/LICENSE` | license (rpm, Arch) |

### Why a bundled Python runtime

Folianto needs current versions of its Python libraries, which differ between distributions and
are often not packaged at all. The packages therefore ship a relocatable CPython build
(python-build-standalone) with all dependencies under `/usr/lib/folianto`, so the same tested
set of libraries runs everywhere. The only system dependency is the C library (glibc 2.28 or
newer). Byte code is compiled at build time with hash-based invalidation, so nothing is written
below `/usr` at runtime.

### systemd units

The services run as the unprivileged user `folianto` with a strict sandbox: the whole file system
is read-only for them (`ProtectSystem=strict`, `ProtectHome=read-only`), except the state
directory `/var/lib/folianto` and the backup directory `/var/backups/folianto`. This enforces that documents in library folders can never be modified.

Services are not started on installation, because the database connection must be configured
first; see `man folianto`. Upgrades restart running services.

## Files

| File | Purpose |
|---|---|
| `nfpm.yaml` | package definition (template; `build.sh` fills in version and metadata per format) |
| `build.sh` | builds the frontend, the wheel, the bundled runtime and the packages |
| `files/` | wrapper script, systemd units, sysusers/tmpfiles, configuration, man page, Debian copyright, lintian overrides |
| `scripts/` | maintainer scripts (post-install, pre-remove, post-remove) |
| `test/` | container-based installation tests |
| `aur/` | Arch User Repository package `folianto-bin` |
| `obs/` | openSUSE Build Service package (rpm spec, Debian source files) |
