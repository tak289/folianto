#!/usr/bin/env bash
# Build the Folianto packages (deb, rpm, Arch Linux) into dist/.
#
# Usage: packaging/build.sh [FORMAT...]     FORMAT: deb, rpm, archlinux, tarball (default: all)
#
# "tarball" is the installed file tree as folianto-VERSION-linux-x86_64.tar.gz, the source for
# builds that cannot download dependencies (openSUSE Build Service, see packaging/obs).
#
# Requires: uv, npm, nfpm, gzip, zstd, binutils (strip). The packages bundle a standalone Python runtime
# (python-build-standalone, installed through uv) and all Python dependencies, so they only
# depend on the C library of the target system.
set -euo pipefail

REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
PACKAGING="$REPO/packaging"
OUT=${OUT:-$REPO/dist}
PYTHON_VERSION=${PYTHON_VERSION:-3.13}
if [ $# -gt 0 ]; then FORMATS=("$@"); else FORMATS=(deb rpm archlinux tarball); fi

RELEASE=${FOLIANTO_RELEASE:-1}
MAINTAINER=${FOLIANTO_MAINTAINER:-"tak289 <50550259+tak289@users.noreply.github.com>"}
HOMEPAGE=${FOLIANTO_HOMEPAGE:-"https://github.com/tak289/folianto"}
SUMMARY="Self-hosted web library server for documents"
SOURCE_DATE_EPOCH=${SOURCE_DATE_EPOCH:-$(git -C "$REPO" log -1 --format=%ct 2>/dev/null || date +%s)}
export SOURCE_DATE_EPOCH

BUILD=$(mktemp -d)
trap 'rm -rf "$BUILD"' EXIT
ROOT="$BUILD/root"
APP="$ROOT/usr/lib/folianto"
DOC="$ROOT/usr/share/doc/folianto"

step() { printf '==> %s\n' "$*"; }

# Version from backend/src/folianto/_version.py (SemVer, maintained by release-please), in the
# form each package format sorts correctly: SemVer for deb and rpm (nFPM turns 0.1.0-dev into
# 0.1.0~dev), and 0.1.0dev for pacman, which sorts letters after a number as a pre-release.
SEMVER=$(sed -n 's/^__version__ = "\([^"]*\)".*/\1/p' "$REPO/backend/src/folianto/_version.py")
[ -n "$SEMVER" ] || { echo "no version in _version.py" >&2; exit 1; }
step "Folianto $SEMVER-$RELEASE (formats: ${FORMATS[*]})"

step "Building the web interface"
(cd "$REPO/frontend" && npm ci --no-audit --no-fund && npm run build) >"$BUILD/frontend.log" 2>&1 ||
    { cat "$BUILD/frontend.log"; exit 1; }
install -d "$ROOT/usr/share/folianto"
cp -R "$REPO/frontend/build" "$ROOT/usr/share/folianto/static"

step "Building the Python wheel"
(cd "$REPO/backend" && uv build --quiet --wheel --out-dir "$BUILD/wheel" &&
    uv export --quiet --frozen --no-dev --no-emit-project --output-file "$BUILD/requirements.txt")

step "Installing Python $PYTHON_VERSION and dependencies"
uv python install --quiet --install-dir "$BUILD/python" "$PYTHON_VERSION"
RUNTIME=$(find "$BUILD/python" -mindepth 1 -maxdepth 1 -type d -name 'cpython-*' | head -n 1)
install -d "$APP"
cp -a "$RUNTIME" "$APP/python"
PY="$APP/python/bin/python3"
PYLIB=$("$PY" -c 'import sysconfig; print(sysconfig.get_path("stdlib"))')
rm -f "$PYLIB/EXTERNALLY-MANAGED"
uv pip install --quiet --python "$PY" --require-hashes -r "$BUILD/requirements.txt"
uv pip install --quiet --python "$PY" --no-deps "$BUILD"/wheel/*.whl

step "Trimming and normalizing the runtime"
# Only the interpreter is used; scripts installed by packages carry build-time paths.
find "$APP/python/bin" -mindepth 1 ! -name python ! -name python3 ! -regex '.*/python3\.[0-9]+' -delete
rm -rf "$APP/python/include" "$APP/python/share" "$APP/python/lib/pkgconfig" \
    "$APP/python/lib/"lib{tcl,tk}* "$APP/python/lib/"{tcl,tk}[0-9]* "$APP/python/lib/itcl"* "$APP/python/lib/thread"* \
    "$PYLIB"/{test,idlelib,tkinter,turtledemo,ensurepip,turtle.py} "$PYLIB"/config-* \
    "$PYLIB"/lib-dynload/_tkinter* "$PYLIB/site-packages/pip" "$PYLIB"/site-packages/pip-*.dist-info
# Development files, sources of compiled extensions, test suites and tooling metadata are not
# needed at runtime.
rm -f "$APP"/python/lib/libpython3.[0-9]*.so "$PYLIB/ctypes/macholib/fetch_macholib"
find "$PYLIB/site-packages" \( -name tests -o -name include -o -name pkgconfig -o -name '.*' \) \
    -prune -exec rm -rf {} +
find "$APP/python" -type f \( -name '*.a' -o -name '*.h' -o -name '*.hpp' -o -name '*.c' -o -name '*.cpp' \
    -o -name '*.pyi' -o -name '*.pxd' -o -name '*.pc' -o -name .empty \) -delete
find "$APP" -name __pycache__ -type d -prune -exec rm -rf {} +
# Only the interpreter is executable; libraries and modules are plain files.
find "$APP" -type f -exec chmod 0644 {} +
find "$APP/python/bin" -type f -exec chmod 0755 {} +
# No debug symbols: strip all ELF objects (dynamic symbols stay, so libraries keep working).
cp "$(readlink -f "$PY")" "$BUILD/interpreter"
find "$APP/python" -type f \( -name '*.so' -o -name '*.so.*' -o -path '*/bin/python3.*' \) \
    -exec strip --strip-all --remove-section=.comment --remove-section=.gnu_debuglink {} +
# The interpreter is optimized after linking, and some versions of strip (binutils 2.42) damage it.
if ! "$PY" -I -B -c '' 2>/dev/null; then
    step "strip damages the Python interpreter, so it keeps its symbols"
    install -m 0755 "$BUILD/interpreter" "$(readlink -f "$PY")"
fi
# Library modules are imported, never run directly: blank their shebang lines, so that no file
# refers to an interpreter outside the package. Line numbers stay unchanged.
grep -rlZ --include='*.py' '^#!' "$APP/python/lib" | xargs -0 -r sed -i '1s/^#!.*$//'

step "Collecting third-party licenses"
install -d "$DOC"
"$PY" -B - "$PYTHON_VERSION" >"$DOC/THIRD-PARTY-LICENSES" <<'PYEOF'
import platform
from importlib.metadata import distributions

def license_of(meta):
    if meta.get("License-Expression"):
        return meta["License-Expression"]
    classifiers = [c.split(" :: ")[-1] for c in meta.get_all("Classifier") or []
                   if c.startswith("License ::")]
    short = (meta.get("License") or "").splitlines()[0:1]
    return "; ".join(classifiers) or (short[0] if short else "see license file")

print("Third-party components bundled with Folianto")
print("=" * 44)
print("\nLicense texts are installed with each component under /usr/lib/folianto/python.\n")
print(f"{'Python (CPython)':40} {platform.python_version():12} PSF-2.0")
print(f"{'Swagger UI':40} {'':12} Apache-2.0")
rows = sorted({(d.metadata["Name"], d.version, license_of(d.metadata)) for d in distributions()},
              key=lambda r: r[0].lower())
for name, version, lic in rows:
    if name.lower() != "folianto":
        print(f"{name:40} {version:12} {lic}")
PYEOF

step "Adding system integration and documentation"
FILES="$PACKAGING/files"
YEAR=$(date -u -d "@$SOURCE_DATE_EPOCH" +%Y)
DATE=$(date -u -d "@$SOURCE_DATE_EPOCH" +%Y-%m-%d)
install -D -m 0755 "$FILES/folianto" "$ROOT/usr/bin/folianto"
install -D -m 0644 "$FILES/folianto.service" "$ROOT/usr/lib/systemd/system/folianto.service"
install -D -m 0644 "$FILES/folianto-worker.service" "$ROOT/usr/lib/systemd/system/folianto-worker.service"
install -D -m 0644 "$FILES/folianto.sysusers" "$ROOT/usr/lib/sysusers.d/folianto.conf"
install -D -m 0644 "$FILES/folianto.tmpfiles" "$ROOT/usr/lib/tmpfiles.d/folianto.conf"
install -D -m 0600 "$FILES/folianto.env" "$ROOT/etc/folianto/folianto.env"
install -D -m 0644 "$REPO/README.md" "$DOC/README.md"
install -D -m 0644 "$REPO/LICENSE" "$ROOT/usr/share/licenses/folianto/LICENSE"
sed -e "s|@MAINTAINER@|$MAINTAINER|" -e "s|@HOMEPAGE@|$HOMEPAGE|" -e "s|@YEAR@|$YEAR|g" \
    "$FILES/copyright" >"$DOC/copyright"
install -d "$ROOT/usr/share/man/man1"
sed -e "s|@VERSION@|$SEMVER|" -e "s|@DATE@|$DATE|" "$FILES/folianto.1" |
    gzip -9n >"$ROOT/usr/share/man/man1/folianto.1.gz"
cp "$FILES/lintian-overrides" "$BUILD/lintian-overrides"
cp -R "$PACKAGING/scripts" "$BUILD/scripts"

# Package changelogs from the matching CHANGELOG.md section: Debian format for the deb,
# chglog format for nFPM (rpm %changelog).
python3 - "$REPO/CHANGELOG.md" "$SEMVER" "$RELEASE" "$MAINTAINER" "$SOURCE_DATE_EPOCH" \
    "$BUILD/changelog.yml" "$BUILD/changelog.Debian" <<'PYEOF'
import datetime, email.utils, json, re, sys, textwrap
path, version, release, packager, epoch, chglog, debian = sys.argv[1:]
text = open(path, encoding="utf-8").read()
# Sections as written by release-please: "## [1.2.0](compare link) (date)", "* entry ([sha](link))".
match = re.search(rf"^## \[{re.escape(version)}\].*?(?=^## |\Z)", text, re.M | re.S)
lines = match.group(0).splitlines() if match else []
notes = [re.sub(r"\s*\(\[[0-9a-f]+\]\([^)]*\)\)|\*\*|\[(#\d+)\]\([^)]*\)", lambda m: m.group(1) or "", line[2:]).strip()
         for line in lines if line.startswith(("* ", "- "))]
notes = notes or ["Development build." if "-" in version else "New upstream release."]
when = datetime.datetime.fromtimestamp(int(epoch), datetime.UTC)
with open(chglog, "w", encoding="utf-8") as out:
    out.write(f"- semver: {json.dumps(version)}\n  date: {when:%Y-%m-%dT%H:%M:%SZ}\n")
    out.write(f"  packager: {json.dumps(packager)}\n  changes:\n")
    out.writelines(f"    - note: {json.dumps(note)}\n" for note in notes)
with open(debian, "w", encoding="utf-8") as out:
    out.write(f"folianto ({version.replace('-', '~')}-{release}) unstable; urgency=medium\n\n")
    for note in notes:
        out.write(textwrap.fill(note, 78, initial_indent="  * ", subsequent_indent="    ") + "\n")
    out.write(f"\n -- {packager}  {email.utils.format_datetime(when)}\n")
PYEOF
gzip -9n <"$BUILD/changelog.Debian" >"$BUILD/changelog.Debian.gz"

# Files get the permissions the packages ship, independent of the umask of the build host.
chmod -R u=rwX,go=rX "$ROOT"
chmod 0600 "$ROOT/etc/folianto/folianto.env"

install -d "$OUT"
compiled=no
for format in deb rpm archlinux tarball; do
    [[ " ${FORMATS[*]} " == *" $format "* ]] || continue
    # Debian compiles byte code at installation time (see postinstall.sh); rpm and pacman
    # packages ship it. Hash-based invalidation keeps the files reproducible.
    if [ "$format" != deb ] && [ "$compiled" = no ]; then
        # A subshell with umask 022, so the byte code is world-readable like the sources.
        (umask 022 && "$PY" -m compileall -q -j 0 --invalidation-mode unchecked-hash \
            -s "$ROOT" -p / "$APP/python/lib" >/dev/null)
        compiled=yes
    fi
    if [ "$format" = tarball ]; then
        step "Packaging the file tree"
        tar --sort=name --mtime="@$SOURCE_DATE_EPOCH" --owner=0 --group=0 --numeric-owner \
            --exclude=./usr/share/doc/folianto/copyright \
            -C "$ROOT" -cf - . | gzip -9n >"$OUT/folianto-$SEMVER-linux-x86_64.tar.gz"
        continue
    fi
    step "Packaging $format"
    if [ "$format" = archlinux ]; then
        version=${SEMVER/-/} schema=none
    else
        version=$SEMVER schema=semver
    fi
    sed -e "s|@VERSION@|$version|" -e "s|@VERSION_SCHEMA@|$schema|" -e "s|@RELEASE@|$RELEASE|" \
        -e "s|@MAINTAINER@|$MAINTAINER|" -e "s|@HOMEPAGE@|$HOMEPAGE|" -e "s|@SUMMARY@|$SUMMARY|" \
        "$PACKAGING/nfpm.yaml" >"$BUILD/nfpm-$format.yaml"
    case "$format" in
        deb) sed -i '/^changelog:/d' "$BUILD/nfpm-$format.yaml" ;; # ships changelog.Debian.gz
        archlinux)
            # pacman shows a one-line description only.
            python3 - "$BUILD/nfpm-$format.yaml" "$SUMMARY" <<'PYEOF'
import re, sys
path, summary = sys.argv[1:]
text = open(path).read()
text = re.sub(r"^description: \|-\n(?:  .*\n|\n)+", f"description: {summary}\n", text, flags=re.M)
open(path, "w").write(text)
PYEOF
            ;;
    esac
    (cd "$BUILD" && nfpm package --config "nfpm-$format.yaml" --packager "$format" --target "$OUT")
    if [ "$format" = archlinux ]; then
        # nFPM records only numeric owners for regular files; pacman packages name them.
        package=$(ls "$OUT"/folianto-*-x86_64.pkg.tar.zst)
        zstd -q -d -c "$package" | python3 -c '
import sys, tarfile
src = tarfile.open(fileobj=sys.stdin.buffer, mode="r|")
dst = tarfile.open(fileobj=sys.stdout.buffer, mode="w|", format=tarfile.PAX_FORMAT)
for member in src:
    if member.uid == 0 and not member.uname:
        member.uname = "root"
    if member.gid == 0 and not member.gname:
        member.gname = "root"
    dst.addfile(member, src.extractfile(member) if member.isfile() else None)
dst.close()' | zstd -q -19 -T0 -f -o "$package.tmp"
        mv "$package.tmp" "$package"
    fi
done
step "Done: packages are in $OUT"
