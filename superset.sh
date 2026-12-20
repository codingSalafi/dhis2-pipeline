#!/usr/bin/env bash
# Runs Superset for this project. Usage: ./superset.sh install|start|stop|status|build
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
HOME_DIR="$HOME/.local/share/dhis2-pipeline"
SS="$HOME_DIR/superset"; VENV="$HOME_DIR/superset-venv"
export SUPERSET_CONFIG_PATH="$SS/superset_config.py" FLASK_APP=superset
PGDATA="$HOME_DIR/pgdata"

reader_login() {
    # Let Postgres accept "superset_reader" from this Ubuntu user, over the local socket only.
    grep -q "^superset " "$PGDATA/pg_ident.conf" || echo "superset $(whoami) superset_reader" >> "$PGDATA/pg_ident.conf"
    if ! grep -q "superset_reader" "$PGDATA/pg_hba.conf"; then
        sed -i '0,/^local/s//local   dhis2   superset_reader   peer map=superset\n&/' "$PGDATA/pg_hba.conf"
    fi
    /usr/lib/postgresql/16/bin/pg_ctl -D "$PGDATA" reload >/dev/null
    bash "$HERE/db.sh" psql -X -q -v ON_ERROR_STOP=1 -f "$HERE/superset/reader.sql"
}

case "${1:-}" in
  install)
    mkdir -p "$SS"; chmod 700 "$SS"
    [ -d "$VENV" ] || python3 -m venv "$VENV"
    "$VENV/bin/pip" install -q --upgrade pip
    "$VENV/bin/pip" install -q -r "$HERE/requirements-superset.txt"
    if [ ! -f "$SS/superset_config.py" ]; then
        # The secret key protects Superset's logins. It stays outside the project folder.
        printf "SECRET_KEY = '%s'\nSQLALCHEMY_DATABASE_URI = 'sqlite:///%s/superset.db'\n" \
            "$(openssl rand -base64 42)" "$SS" > "$SS/superset_config.py"
        chmod 600 "$SS/superset_config.py"
    fi
    if [ ! -f "$SS/admin_password" ]; then
        openssl rand -base64 18 > "$SS/admin_password"; chmod 600 "$SS/admin_password"
    fi
    bash "$HERE/db.sh" start >/dev/null
    reader_login
    "$VENV/bin/superset" db upgrade 2>&1 | tail -1
    "$VENV/bin/superset" fab list-users 2>/dev/null | grep -q "username:admin" || \
        "$VENV/bin/superset" fab create-admin --username admin --firstname Project --lastname Admin \
            --email admin@localhost --password "$(cat "$SS/admin_password")" >/dev/null
    "$VENV/bin/superset" init >/dev/null 2>&1
    echo "Superset installed. Admin password is in $SS/admin_password" ;;
  start)
    bash "$HERE/db.sh" start >/dev/null
    if [ -f "$SS/pid" ] && kill -0 "$(cat "$SS/pid")" 2>/dev/null; then echo "Already running"; exit 0; fi
    nohup "$VENV/bin/superset" run -h 127.0.0.1 -p 8088 --with-threads > "$SS/superset.log" 2>&1 &
    echo $! > "$SS/pid"
    for _ in $(seq 60); do curl -sf http://127.0.0.1:8088/health >/dev/null && break; sleep 1; done
    echo "Superset is running at http://localhost:8088" ;;
  stop)   [ -f "$SS/pid" ] && kill "$(cat "$SS/pid")" && rm -f "$SS/pid"; echo "Stopped" ;;
  status) [ -f "$SS/pid" ] && kill -0 "$(cat "$SS/pid")" 2>/dev/null && echo "Running" || echo "Not running" ;;
  build)  "$VENV/bin/python" "$HERE/superset/build_dashboard.py" ;;
  *) echo "Usage: ./superset.sh install|start|stop|status|build"; exit 2 ;;
esac
