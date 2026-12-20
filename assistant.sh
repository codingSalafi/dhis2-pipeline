#!/usr/bin/env bash
# Runs the question assistant for this project inside Ubuntu.
# Usage: ./assistant.sh setup | ask "question" [--provider claude|openai|kimi] | serve | eval [--provider ...] | models --provider ...
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
HOME_DIR="$HOME/.local/share/dhis2-pipeline"
PGDATA="$HOME_DIR/pgdata"; VENV="$HOME_DIR/venv"

reader_login() {
    # Let Postgres accept "assistant_reader" from this Ubuntu user, over the local socket only.
    grep -q "^assistant " "$PGDATA/pg_ident.conf" || echo "assistant $(whoami) assistant_reader" >> "$PGDATA/pg_ident.conf"
    if ! grep -q "assistant_reader" "$PGDATA/pg_hba.conf"; then
        sed -i '0,/^local/s//local   dhis2   assistant_reader   peer map=assistant\n&/' "$PGDATA/pg_hba.conf"
    fi
    /usr/lib/postgresql/16/bin/pg_ctl -D "$PGDATA" reload >/dev/null
    # Run every time: dbt rebuilds the tables, which drops their grants.
    bash "$HERE/db.sh" psql -X -q -v ON_ERROR_STOP=1 -f "$HERE/assistant/reader.sql"
}

cmd="${1:-}"; shift || true
case "$cmd" in
  setup)
    "$VENV/bin/pip" install -q -r "$HERE/requirements-ubuntu.txt"
    reader_login; echo "Assistant ready." ;;
  ask|serve|eval|models)
    bash "$HERE/db.sh" start >/dev/null; reader_login
    cd "$HERE"; exec "$VENV/bin/python" -m "assistant.$cmd" "$@" ;;
  *) echo "Usage: ./assistant.sh setup|ask|serve|eval|models"; exit 2 ;;
esac
