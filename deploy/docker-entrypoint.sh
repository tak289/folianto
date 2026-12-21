#!/bin/sh
# Entry point of the Folianto container image.
#
# Started as root (the default), it prepares the mounted folders and then runs the command as
# the unprivileged user "folianto":
# - /var/lib/folianto (data) and /var/backups/folianto (backups) are handed to that user, since
#   bind-mounted host folders usually belong to someone else;
# - /etc/folianto/folianto.env (configuration, mounted read-only) is copied to a private file
#   that only this user can read, whoever owns it on the host.
# Started as another user (`user:` in the compose file), it runs the command unchanged.
set -eu

CONFIG=${FOLIANTO_CONFIG_FILE:-/etc/folianto/folianto.env}
RUNTIME=/run/folianto

if [ "$(id -u)" != 0 ]; then
    exec "$@"
fi

for dir in /var/lib/folianto /var/backups/folianto; do
    mkdir -p "$dir"
    find "$dir" \( ! -user folianto -o ! -group folianto \) -exec chown folianto:folianto {} +
done
chmod 0750 /var/lib/folianto /var/backups/folianto

if [ -f "$CONFIG" ]; then
    install -d -m 0700 -o folianto -g folianto "$RUNTIME"
    install -m 0600 -o folianto -g folianto "$CONFIG" "$RUNTIME/folianto.env"
    export FOLIANTO_CONFIG_FILE="$RUNTIME/folianto.env"
fi

exec setpriv --reuid=folianto --regid=folianto --init-groups --inh-caps=-all -- "$@"
