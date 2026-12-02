#!/usr/bin/env bash
# First-time server setup for ripadb API.
# Run as root (or with sudo) on the remote server, after the code has been
# synced to $INSTALL_DIR with `make sync` (see deploy/README.md).
set -euo pipefail

INSTALL_DIR=/opt/ripadb
HOME_DIR=/var/lib/ripadb
DB_NAME=ripadb

if [ ! -f "$INSTALL_DIR/deploy/ripadb-api.service" ]; then
    echo "ERROR: code not found in $INSTALL_DIR; run \`make sync\` locally first" >&2
    exit 1
fi

echo "==> Creating ripadb system user..."
if ! id ripadb &>/dev/null; then
    useradd -r -s /usr/sbin/nologin -d "$HOME_DIR" -m ripadb
else
    # Update home dir if user already exists with old home
    usermod -d "$HOME_DIR" ripadb
    mkdir -p "$HOME_DIR"
    chown ripadb:ripadb "$HOME_DIR"
fi

echo "==> Creating Postgres role and granting access..."
if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='ripadb'" | grep -q 1; then
    sudo -u postgres psql -c "CREATE ROLE ripadb LOGIN;"
fi
sudo -u postgres psql -c "GRANT CONNECT ON DATABASE $DB_NAME TO ripadb;"
sudo -u postgres psql -d "$DB_NAME" -c "GRANT USAGE ON SCHEMA public TO ripadb;"
sudo -u postgres psql -d "$DB_NAME" -c "GRANT SELECT ON ALL TABLES IN SCHEMA public TO ripadb;"
sudo -u postgres psql -d "$DB_NAME" -c "ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO ripadb;"

echo "==> Setting up environment file..."
mkdir -p /etc/ripadb
cat > /etc/ripadb/env <<EOF
DATABASE_URL="dbname=$DB_NAME"
EOF
chmod 640 /etc/ripadb/env
chown root:ripadb /etc/ripadb/env

echo "==> Installing uv for ripadb user..."
sudo -u ripadb env HOME="$HOME_DIR" sh -c 'curl -LsSf https://astral.sh/uv/install.sh | sh'

echo "==> Installing systemd service..."
ln -sf "$INSTALL_DIR/deploy/ripadb-api.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now ripadb-api

echo "==> Done. Check status with: systemctl status ripadb-api"
