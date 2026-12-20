#!/usr/bin/env bash
# Runs dbt for this project inside Ubuntu. Example: ./dbt.sh build
set -euo pipefail
cd "$(dirname "$0")/dbt"
export DBT_PROFILES_DIR=.
exec "$HOME/.local/share/dhis2-pipeline/venv/bin/dbt" "$@"
