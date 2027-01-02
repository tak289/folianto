#!/bin/sh
# Install, exercise, lint and remove a Folianto package inside a distribution container.
# Called by run.sh; expects the packages under /dist and a PostgreSQL URL in $DATABASE_URL.
#
# Usage: in-container.sh debian|opensuse|arch
set -eu

DISTRO=$1
PY=/usr/lib/folianto/python/bin/python3
fail() { echo "FAIL: $*" >&2; exit 1; }
ok() { echo "ok: $*"; }
as_folianto() { runuser -u folianto -- env FOLIANTO_DATABASE_URL="$DATABASE_URL" "$@"; }

http_get() {
    "$PY" -I -c 'import sys, urllib.request; sys.stdout.buffer.write(urllib.request.urlopen(sys.argv[1], timeout=5).read())' "$1"
}

echo "--- Installing on $DISTRO"
case "$DISTRO" in
    debian)
        # Slim images exclude documentation and man pages from installation; keep them.
        grep -l path-exclude /etc/dpkg/dpkg.cfg.d/* 2>/dev/null | xargs -r rm -f
        export DEBIAN_FRONTEND=noninteractive
        apt-get update -qq
        apt-get install -y -qq --no-install-recommends /dist/folianto_*.deb lintian >/dev/null
        ;;
    opensuse)
        sed -i 's/^rpm.install.excludedocs.*/# &/' /etc/zypp/zypp.conf # keep docs and man pages
        zypper --non-interactive --quiet install --no-recommends --allow-unsigned-rpm \
            /dist/folianto-*.rpm rpmlint util-linux >/dev/null
        ;;
    arch)
        sed -i '/^NoExtract/d' /etc/pacman.conf # keep docs and man pages
        pacman -Syu --noconfirm --quiet namcap >/dev/null
        pacman -U --noconfirm /dist/folianto-*.pkg.tar.zst >/dev/null
        bsdtar -xOf /dist/folianto-*.pkg.tar.zst .INSTALL | sed -n '/post_upgrade/,/^}/p' |
            grep 'systemctl try-restart' >/dev/null || fail "an upgrade does not restart the services"
        pacman -U --noconfirm /dist/folianto-*.pkg.tar.zst >/dev/null # runs as an upgrade
        ;;
    *) fail "unknown distribution $DISTRO" ;;
esac
ok "package installed"

echo "--- Checking the installation"
folianto --version | grep -q '^folianto ' || fail "folianto --version"
ok "$(folianto --version)"
getent passwd folianto >/dev/null || fail "system user folianto missing"
ok "system user: $(getent passwd folianto)"
[ "$(stat -c '%U:%G %a' /var/lib/folianto)" = "folianto:folianto 750" ] || fail "state directory"
ok "state directory /var/lib/folianto"
[ "$(stat -c '%U:%G %a' /var/backups/folianto)" = "folianto:folianto 750" ] || fail "backup directory"
ok "backup directory /var/backups/folianto"
[ "$(stat -c '%U %a' /etc/folianto/folianto.env)" = "root 600" ] || fail "configuration file mode"
ok "configuration /etc/folianto/folianto.env (root, 0600)"
for file in /usr/share/man/man1/folianto.1.gz /usr/lib/systemd/system/folianto.service \
    /usr/lib/systemd/system/folianto-worker.service /usr/lib/sysusers.d/folianto.conf \
    /usr/lib/tmpfiles.d/folianto.conf /usr/share/doc/folianto/README.md \
    /usr/share/doc/folianto/THIRD-PARTY-LICENSES /usr/share/folianto/static/index.html; do
    [ -f "$file" ] || fail "missing $file"
done
case "$DISTRO" in
    debian) [ -f /usr/share/doc/folianto/copyright ] || fail "missing Debian copyright file" ;;
    *) [ -f /usr/share/licenses/folianto/LICENSE ] || fail "missing license file" ;;
esac
ok "documentation, man page, systemd units"
unreadable=$(find /usr/lib/folianto /usr/share/folianto ! -perm -o=r -print -quit)
[ -z "$unreadable" ] || fail "not world-readable: $unreadable"
ok "all application files are world-readable"
if command -v systemd-analyze >/dev/null 2>&1; then
    systemd-analyze verify --man=no /usr/lib/systemd/system/folianto.service \
        /usr/lib/systemd/system/folianto-worker.service || fail "systemd-analyze verify"
    ok "systemd units verified"
fi

echo "--- Running the application"
as_folianto "$PY" -I -c '
import pymupdf
from pathlib import Path
from folianto.pdf import extract
Path("/tmp/library").mkdir()
with pymupdf.open() as doc:
    for _ in range(3):
        doc.new_page().insert_text((72, 72), "Folianto package test")
    doc.save("/tmp/library/sample.pdf")
assert extract(Path("/tmp/library/sample.pdf")).page_count == 3
' || fail "PDF processing"
ok "PDF processing"

as_folianto folianto migrate >/tmp/migrate.log 2>&1 || { cat /tmp/migrate.log; fail "migrate"; }
ok "database migrated"
as_folianto folianto serve >/tmp/serve.log 2>&1 &
as_folianto folianto worker >/tmp/worker.log 2>&1 &
i=0
until http_get http://127.0.0.1:8000/api/v1/health >/dev/null 2>&1; do
    i=$((i + 1))
    [ "$i" -lt 30 ] || { cat /tmp/serve.log; fail "server did not start"; }
    sleep 1
done
ok "server started"
http_get http://127.0.0.1:8000/api/v1/setup | grep -q '"setup_required":true' || fail "/api/v1/setup"
ok "GET /api/v1/setup reads the database: $(http_get http://127.0.0.1:8000/api/v1/setup)"
as_folianto folianto setup-code | grep -Eq '^([A-Z2-9]{4}-){2}[A-Z2-9]{4}$' || fail "folianto setup-code"
ok "folianto setup-code prints the code for the setup wizard"
http_get http://127.0.0.1:8000/ | grep -q '<title>Folianto</title>' || fail "web interface"
ok "GET / serves the web interface"
http_get http://127.0.0.1:8000/api/docs | grep -q '/swagger-ui/swagger-ui-bundle.js' || fail "/api/docs"
http_get http://127.0.0.1:8000/swagger-ui/swagger-ui-bundle.js >/dev/null || fail "Swagger UI assets"
ok "GET /api/docs uses the bundled Swagger UI"
http_get http://127.0.0.1:8000/pdfjs/wasm/jbig2.wasm >/dev/null || fail "PDF.js decoders"
ok "PDF.js decoders are installed"

as_folianto "$PY" -I -c '
import asyncio
from sqlalchemy import select
from folianto import jobs, libraries
from folianto.db import session_scope
from folianto.models import Document, DocumentStatus

async def main() -> None:
    async with session_scope() as db:
        library = await libraries.save_library(
            db, None, name="Test", description="", folders=["/tmp/library"], group_ids=[])
    async with jobs.app.open_async():
        await jobs.defer_scan(library.id)
    for _ in range(60):
        async with session_scope() as db:
            document = await db.scalar(select(Document))
            if document is not None and document.status == DocumentStatus.INDEXED:
                return
        await asyncio.sleep(1)
    raise SystemExit("the document was not indexed")

asyncio.run(main())
' || { cat /tmp/worker.log; fail "background job"; }
ok "library scanned and document indexed by the worker"
as_folianto "$PY" -I -c 'import numpy, onnxruntime, pymupdf.layout' || fail "importing native libraries"
ok "native libraries load (numpy, onnxruntime, pymupdf.layout)"
pkill -u folianto || true
sleep 1

echo "--- Linting the package"
case "$DISTRO" in
    debian) lintian --fail-on error --info /dist/folianto_*.deb ;;
    opensuse) rpmlint -r /packaging/files/folianto.rpmlintrc /dist/folianto-*.rpm ;;
    arch)
        namcap /dist/folianto-*.pkg.tar.zst | tee /tmp/namcap.log
        # The bundled Python runtime provides the modules namcap attributes to "python".
        if grep ' E: ' /tmp/namcap.log | grep -qv 'Dependency python detected'; then
            fail "namcap reported errors"
        fi
        ;;
esac
ok "lint finished"

echo "--- Removing the package"
case "$DISTRO" in
    debian)
        apt-get remove -y -qq folianto >/dev/null
        [ -f /etc/folianto/folianto.env ] || fail "configuration removed by 'remove'"
        apt-get purge -y -qq folianto >/dev/null
        [ ! -e /etc/folianto/folianto.env ] || fail "configuration left after 'purge'"
        ;;
    opensuse) zypper --non-interactive --quiet remove folianto >/dev/null ;;
    arch) pacman -R --noconfirm folianto >/dev/null ;;
esac
if [ -e /usr/bin/folianto ] || [ -e /usr/lib/folianto ]; then fail "files left after removal"; fi
ok "package removed cleanly"
echo "PASSED: $DISTRO"
