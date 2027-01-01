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
are attached to the GitHub release (see [CONTRIBUTING.md](../CONTRIBUTING.md#releases)) together
with `SHA256SUMS` and a signed build provenance; [docs/security.md](../docs/security.md) shows how
to check them.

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
updpkgsums && makepkg --printsrcinfo > .SRCINFO               # real checksum, never SKIP
grep sha256sums .SRCINFO                                     # must equal SHA256SUMS of the release
namcap PKGBUILD && makepkg -f && git commit -am "Update to VERSION" && git push
```

### openSUSE Build Service

`obs/` holds an OBS package that builds rpm packages (`folianto.spec`, for openSUSE and Fedora)
and deb packages (`folianto.dsc` and `debian.*`, for Debian and Ubuntu) and publishes them as
signed repositories. Only `_service` is checked in on OBS. Its source services take everything
else from the latest release, without manual edits per release:

1. `obs_scm` checks out the latest tag `v*` and extracts the spec and the Debian files from it.
2. `set_version` writes the version of that tag into the spec, the `.dsc` and `debian.changelog`.
3. `download_files` fetches the sources of the spec: the release's file tree (`Source0`) and
   `folianto-rpmlintrc` (`Source1`), the rpmlint filters for the bundled Python runtime.

After each release, the release workflow runs `.github/workflows/obs.yml`, which triggers these
services with an OBS token; OBS then rebuilds and publishes the packages. The workflow can also
be started by hand (Actions, openSUSE Build Service, Run workflow). OBS fetches the repository
and the release anonymously, so the GitHub repository must be public.

`project.xml` defines the OBS project `home:<user>:folianto` with its repositories: openSUSE
Tumbleweed and Leap 16.0, Fedora 44 and 45, Debian 13, Ubuntu 24.04 and 26.04 (x86_64).

One-time setup, with [osc](https://github.com/openSUSE/osc) (replace `USER` with the OBS user
name; the web interface offers the same under Subprojects, Repositories, Meta and Manage Your
Tokens):

```sh
sed 's/USER/<obs-user>/g' packaging/obs/project.xml > /tmp/project.xml
osc meta prj -F /tmp/project.xml home:USER:folianto
osc checkout home:USER:folianto && cd home:USER:folianto
osc mkpac folianto && cp <folianto>/packaging/obs/_service folianto/
osc add folianto/_service && osc commit -m "Build Folianto from its GitHub releases" folianto
osc token --create home:USER:folianto folianto    # operation runservice, bound to the package
```

`_service` on OBS is not updated from the repository. After a change to
`packaging/obs/_service`, copy it to the OBS package again (`cp`, `osc commit` as above, or edit
it in the web interface); the commit runs the services.

Store the token's secret as the repository secret `OBS_TOKEN` (Settings, Secrets and variables,
Actions). It can only run the services of this one package; no OBS password is stored anywhere.
For another OBS instance set the repository variable `OBS_API` (default
`https://api.opensuse.org`).

The repositories are published at
`https://download.opensuse.org/repositories/home:/USER:/folianto/<repository>/`, for example
`openSUSE_Tumbleweed`, `Fedora_44` or `Debian_13`; each holds a `.repo` file (rpm) or a
`Release.key` (deb) for adding it to the package manager.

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
