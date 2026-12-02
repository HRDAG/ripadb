# Deployment

ripadb is deployed to a DigitalOcean droplet accessible via SSH as `hrdag0`.
The API runs as a dedicated `ripadb` system user behind an nginx reverse proxy
at `/ripa`.

## Prerequisites on the remote server

- PostgreSQL installed with a `ripadb` database
- `uv` installed for the `ripadb` user (setup script handles this)
- nginx configured to reverse proxy to `127.0.0.1:8001`
- SSH access configured (e.g. `~/.ssh/config` entry for `hrdag0`)

## First-time setup

The server never talks to GitHub: code is pushed from the local machine with
rsync (see Deploying). For a fresh server, create the code directory owned by
your SSH user, sync the code, then run the setup script from the synced copy:

```bash
ssh hrdag0 'sudo install -d -o "$USER" /opt/ripadb'
make sync
ssh hrdag0 sudo bash /opt/ripadb/deploy/setup-server.sh
make deploy
```

The setup script:

1. Creates a `ripadb` system user (no login shell, home at `/var/lib/ripadb`)
2. Creates a `ripadb` Postgres role with read-only access to the database
3. Writes `/etc/ripadb/env` with `DATABASE_URL` (readable only by `ripadb`)
4. Installs `uv` for the `ripadb` user
5. Symlinks the systemd unit into `/etc/systemd/system/` and enables it

### What the setup configures

- **System user**: `ripadb` (no shell, home at `/var/lib/ripadb`)
- **Code location**: `/opt/ripadb` (owned by the deploying SSH user,
  world-readable; the service only reads it)
- **Database access**: Postgres role `ripadb` with SELECT-only grants via
  peer auth (the Unix user `ripadb` authenticates as Postgres role `ripadb`)
- **Environment**: `/etc/ripadb/env` contains `DATABASE_URL=dbname=ripadb`
- **Hardening**: `NoNewPrivileges`, `ProtectHome`, `ProtectSystem=strict`,
  `PrivateTmp`, `ReadOnlyPaths=/opt/ripadb`

## Deploying

From the local machine, on the branch you want to deploy (normally `main`):

```bash
make deploy        # code + database
make deploy-code   # code only (skips the pg_dump)
```

Steps (each is also its own target):

1. `make sync`: exports the committed `HEAD` with `git archive`, renders
   the articles from it (`api/src/content/rendered/`), writes the commit
   hash to `REVISION`, and mirrors it to `/opt/ripadb` with
   `rsync --delete`. Uncommitted changes are not deployed. Server-only
   files (`.venv/`, `uv.lock`) are left alone.
2. `make deploy-db`: streams `pg_dump` from local Postgres into `pg_restore`
   on `hrdag0` (no intermediate file)
3. `make restart`: `systemctl daemon-reload` (picks up changes to the unit
   file) and restarts `ripadb-api` (`uv run` resolves deps on start)

Check what is deployed with `ssh hrdag0 cat /opt/ripadb/REVISION`. Preview a
sync with `make sync RSYNC_FLAGS="--dry-run --itemize-changes"`.

To override defaults:

```bash
make deploy REMOTE_HOST=other-server REMOTE_DIR=/other/path DB_NAME=ripadb_test
```

## Managing the service

```bash
# View status
ssh hrdag0 sudo systemctl status ripadb-api

# Tail logs
ssh hrdag0 journalctl -u ripadb-api -f

# Restart manually
ssh hrdag0 sudo systemctl restart ripadb-api

# Stop
ssh hrdag0 sudo systemctl stop ripadb-api
```

## Service configuration

The systemd unit file is `deploy/ripadb-api.service`. Key settings:

- Runs as system user `ripadb` (no shell, minimal privileges)
- Binds to `127.0.0.1:8001` (nginx handles public traffic)
- Auto-restarts on failure (5s delay)
- Environment loaded from `/etc/ripadb/env`
- Systemd hardening directives enabled

If you change the service file, reload on the server:

```bash
ssh hrdag0 sudo systemctl daemon-reload
ssh hrdag0 sudo systemctl restart ripadb-api
```

## Postgres peer auth

The `ripadb` system user authenticates to Postgres via peer auth (Unix user
matches Postgres role). If your `pg_hba.conf` doesn't allow this by default,
add:

```
local   ripadb   ripadb   peer
```

Then `sudo systemctl reload postgresql`.
