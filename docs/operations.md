# Folders, configuration and backups

Folianto keeps its files in the usual Linux places, both in the native packages and in the
container image:

| Folder | Contents | Setting |
|---|---|---|
| `/etc/folianto` | configuration: `folianto.env`, optionally TLS certificates | `FOLIANTO_CONFIG_FILE` (the file) |
| `/var/lib/folianto` | Folianto's own data, e.g. the self-signed certificate (`tls/`) | `FOLIANTO_DATA_DIR` |
| `/var/backups/folianto` | database backups | `FOLIANTO_BACKUP_DIR` |

Everything else Folianto knows (users, libraries, extracted text, OCR results, thumbnails,
embeddings) is in the PostgreSQL database. Document folders are only ever read, so they need
no backup from Folianto's side.

## Configuration

Settings are `FOLIANTO_*` variables (all of them are listed in the README and in
`man folianto`). Folianto reads them, in this order of precedence, from

1. the environment,
2. `.env` in the working directory,
3. `/etc/folianto/folianto.env`, or the file named by `FOLIANTO_CONFIG_FILE`.

A file that does not exist or cannot be read is skipped.

## Docker Compose

The compose stack in `deploy/` maps the three folders, plus the database files, to folders
next to `compose.yaml`:

```text
deploy/
  compose.yaml
  .env                 POSTGRES_* credentials, published port, locations of the folders below
  config/
    folianto/          → /etc/folianto in app and worker (read-only)
      folianto.env       Folianto's settings
    postgres/          → /etc/postgresql in postgres (read-only)
      postgresql.conf    loads conf.d/
      conf.d/*.conf      your PostgreSQL tuning
  data/
    folianto/          → /var/lib/folianto
    postgres/          → /var/lib/postgresql (the database files)
  backups/             → /var/backups/folianto
```

Set `CONFIG_DIR`, `DATA_DIR` and `BACKUP_DIR` in `.env` to keep them elsewhere, for example
`DATA_DIR=/srv/folianto/data` and `BACKUP_DIR=/mnt/backup/folianto`. The images hold nothing
that is not in these folders; they can be pulled or built again at any time.

**What to back up:** `config/`, `.env` and `backups/`. `data/postgres` holds the live database
files, which are only consistent while PostgreSQL is stopped; the backups in `backups/` are the
safe copy of the database. `data/folianto` only holds what Folianto can create again.

The image starts as root, hands `/var/lib/folianto` and `/var/backups/folianto` to the user
`folianto` (fixed user and group id 990), copies `/etc/folianto/folianto.env` to a file only that
user can read, and then runs Folianto as `folianto`. With `user:` set in the compose file it
skips these steps; the folders must then be writable for that user.

### Tuning PostgreSQL

The `postgres` service starts with `config/postgres/postgresql.conf`, which sets only what the
container needs and then reads every `*.conf` file in `config/postgres/conf.d/` in alphabetical
order. Put your settings there, e.g. in the prepared `10-folianto.conf`:

```ini
shared_buffers = 1GB
effective_cache_size = 3GB
maintenance_work_mem = 256MB
```

Then `docker compose restart postgres`, and check with
`docker compose exec postgres psql -U folianto -c "SHOW shared_buffers"`. Settings that are not
in these files keep PostgreSQL's defaults. Keeping your changes in `conf.d/` instead of in a
full copy of `postgresql.conf` makes them easy to see and survives updates of the image.

### Moving from the named volume

Up to version 0.9.0 the database files were in the named volume `folianto_postgres-data`. To
move them into `data/postgres`:

```sh
docker compose down
mkdir -p data/postgres
docker run --rm -v folianto_postgres-data:/from -v "$PWD/data/postgres:/to" \
  docker.io/library/alpine cp -a /from/. /to/
docker compose up -d
docker volume rm folianto_postgres-data     # once everything works
```

## Native packages

The packages use the same folders: `/etc/folianto/folianto.env` (root only, mode 0600, read by
the systemd units), the state directory `/var/lib/folianto` and `/var/backups/folianto`, both
created by `systemd-tmpfiles` and owned by `folianto`. The services may write only to these
two; for a backup directory elsewhere, set `FOLIANTO_BACKUP_DIR` in `folianto.env` and allow
it with a drop-in (`sudo systemctl edit folianto.service folianto-worker.service`):

```ini
[Service]
ReadWritePaths=/mnt/backup/folianto
```

PostgreSQL is configured as the distribution does it: on Debian in
`/etc/postgresql/<version>/main/conf.d/*.conf`, on openSUSE and Arch Linux in
`postgresql.conf` in the data directory (`/var/lib/pgsql/data`, `/var/lib/postgres/data`).

## Read access to document folders

Folianto runs as its own user `folianto` (in the container: user id 990), never as you. It needs
to **read** the library folders: read permission on the files, read and execute (`rX`) on the
folders, and execute (`x`, "pass through") on every folder above them. Folders in a home
directory are usually private to their owner (`/home/alice` with mode 0700 or 0750), so
Folianto cannot see them even though it may read the rest of the file system.

The cleanest way that changes neither owner nor mode is an access control list (ACL; package
`acl`, supported by ext4, XFS, Btrfs and ZFS on Linux). For a library in
`/home/alice/Documents/Manuals`:

```sh
# Native packages: the user "folianto"
sudo setfacl -m u:folianto:x /home/alice /home/alice/Documents
sudo setfacl -R -m u:folianto:rX /home/alice/Documents/Manuals
sudo setfacl -R -d -m u:folianto:rX /home/alice/Documents/Manuals   # also for new files

# Docker: the same with the container's user id
sudo setfacl -m u:990:x /home/alice /home/alice/Documents
sudo setfacl -R -m u:990:rX /home/alice/Documents/Manuals
sudo setfacl -R -d -m u:990:rX /home/alice/Documents/Manuals
```

`x` on the parent folders lets Folianto pass through them to the library, but not list or read
anything else in them. Check with `sudo -u folianto ls /home/alice/Documents/Manuals` (native) or
`docker compose exec -u 990 worker ls /libraries/manuals`. `getfacl` shows the entries, and
`setfacl -R -x u:folianto …` removes them again.

Alternatives:

- **A shared group.** Give the folders a group, e.g. `documents`, with read permission
  (`chgrp -R documents …`, `chmod -R g+rX …`, `chmod g+s` on folders so new files inherit the
  group) and add `folianto` to it (`sudo usermod -aG documents folianto`, then restart the
  services). In Docker, use the numeric group id with `user: "990:990"` and
  `group_add: ["<gid>"]` in the compose file; the image's entry point is then skipped, so the
  data and backup folders must belong to user 990 already.
- **Documents outside the home directory**, e.g. in `/srv/documents`, owned by you and readable
  for everyone or for a shared group. This also keeps Folianto out of your home directory.

Whatever you choose, Folianto never needs write access: library folders are mounted read-only
in Docker, and the native services see the whole file system read-only.

## Backups

A backup is a dump of the database in `pg_dump`'s custom format, written to the backup directory
as `folianto-<UTC time>-<manual|scheduled>.dump` (mode 0600: it contains password hashes and
tokens). The job queue's contents are left out. Backups are made by the worker:

- **On request:** administrators click **Back up now** under **Administration → Backups**, where
  they can also download and delete backups, and see whether the last backup failed. These
  backups are kept until they are deleted.
- **On a schedule:** scheduled backups are off until an administrator switches them on, in the
  same place: daily or weekly on a chosen day, at a time in a chosen time zone, keeping the
  newest *n* scheduled backups (older ones are deleted). The schedule is stored in the database.
  The worker checks every five minutes whether a backup is due, so no cron daemon is needed,
  also not in a container; a missed time (worker stopped) is caught up when it runs again, and
  a failed backup is tried again at the next planned time.
- **Through the API:** `/api/v1/backups` (list, make), `/api/v1/backups/{name}` (download,
  delete) and `/api/v1/backups/schedule` (set the schedule), for administrators.
- **From the command line:** `folianto backup` (native: `sudo folianto backup`; Docker:
  `docker compose exec worker folianto backup`).

`pg_dump` must not be older than the PostgreSQL server. The container image contains the client
programs of PostgreSQL 18; with the packages, install the client of your server's version
(`FOLIANTO_PG_DUMP` and `FOLIANTO_PG_RESTORE` point to other programs).

While a backup is written, its name ends in `.partial`. What an interrupted backup leaves behind
(after a crash or a power failure) is deleted within a few minutes of the next start.

Copy the backup directory to another disk or machine regularly: a backup on the same disk as
the database does not help when that disk fails.

### Restoring a backup

`folianto restore` replaces the contents of the database with a backup, in one transaction: if
it fails, the database stays as it was. It needs `psql`, which is installed with `pg_restore`.
Stop the server and the worker first:

```sh
# Docker Compose
docker compose stop app worker
docker compose run --rm --no-deps app folianto restore folianto-20270101T023000Z-scheduled.dump --yes
docker compose up -d

# Native packages
sudo systemctl stop folianto.service folianto-worker.service
sudo folianto restore folianto-20270101T023000Z-scheduled.dump --yes
sudo systemctl start folianto.service folianto-worker.service
```

A bare file name refers to the backup directory; a path can point anywhere. The server runs
the database migrations at start, so a backup of an older version is brought up to date.

Tables of other programs in the same database are kept. A backup made with semantic search needs
the extension pgvector: if Folianto's database user may not create extensions, create it as an
administrator before restoring into a new database (`CREATE EXTENSION vector`).
