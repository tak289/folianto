#!/bin/sh
# Runs after installation and upgrade (deb, rpm and pacman).
set -e

if command -v systemd-sysusers >/dev/null 2>&1; then
    systemd-sysusers folianto.conf
elif ! getent passwd folianto >/dev/null; then
    useradd --system --user-group --home-dir /var/lib/folianto \
        --shell "$(command -v nologin || echo /bin/false)" \
        --comment "Folianto document library server" folianto
fi

if command -v systemd-tmpfiles >/dev/null 2>&1; then
    systemd-tmpfiles --create folianto.conf
else
    install -d -m 0750 -o folianto -g folianto /var/lib/folianto /var/backups/folianto
fi

# Debian packages ship no byte code (Debian policy); compile it here, as dh_python3 does.
# Packages for other distributions already contain it.
RUNTIME=/usr/lib/folianto/python
if [ -z "$(find "$RUNTIME/lib" -name '*.pyc' -print -quit)" ] || [ -e "$RUNTIME/.bytecode-compiled" ]; then
    "$RUNTIME/bin/python3" -I -m compileall -q -j 0 --invalidation-mode unchecked-hash \
        "$RUNTIME/lib" >/dev/null
    touch "$RUNTIME/.bytecode-compiled"
fi

if [ -d /run/systemd/system ]; then
    systemctl daemon-reload
    # Restart running services after an upgrade; services are not started on first install
    # because the database connection has to be configured first.
    systemctl try-restart folianto.service folianto-worker.service
fi
