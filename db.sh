#!/usr/bin/env bash
# Runs this project's own private Postgres, without sudo. Usage: ./db.sh start|stop|status|psql
set -euo pipefail
BIN=/usr/lib/postgresql/16/bin
HOME_DIR="$HOME/.local/share/dhis2-pipeline"
DATA="$HOME_DIR/pgdata"; RUN="$HOME_DIR/run"
export PGHOST="$RUN" PGPORT=5433
case "${1:-}" in
  start)
    mkdir -p "$RUN"; chmod 700 "$HOME_DIR" "$RUN"
    if [ ! -f "$DATA/PG_VERSION" ]; then
      "$BIN/initdb" -D "$DATA" --auth=peer --encoding=UTF8 --locale=C.UTF-8 >/dev/null
      # Local socket only: nothing on the network can reach it.
      printf "listen_addresses = ''\nport = 5433\nunix_socket_directories = '%s'\n" "$RUN" >> "$DATA/postgresql.conf"
    fi
    "$BIN/pg_ctl" -D "$DATA" status >/dev/null || "$BIN/pg_ctl" -D "$DATA" -l "$HOME_DIR/postgres.log" -w start >/dev/null
    psql -d postgres -Atc "select 1 from pg_database where datname='dhis2'" | grep -q 1 || createdb dhis2
    echo "Postgres is running, database: dhis2" ;;
  stop)   "$BIN/pg_ctl" -D "$DATA" -m fast stop ;;
  status) "$BIN/pg_ctl" -D "$DATA" status ;;
  psql)   shift; exec psql -d dhis2 "$@" ;;
  *) echo "Usage: ./db.sh start|stop|status|psql"; exit 2 ;;
esac
