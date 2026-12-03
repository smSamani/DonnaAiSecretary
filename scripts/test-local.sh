#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
PG_BIN="${PG_BIN:-/opt/homebrew/opt/postgresql@17/bin}"
PYTHON="${PYTHON:-.venv/bin/python}"
T=$(mktemp -d /tmp/donna-v2-pg.XXXXXX)
PORT="${DONNA_TEST_PORT:-55479}"
cleanup() {
  "$PG_BIN/pg_ctl" -D "$T/data" stop -m fast >/dev/null 2>&1 || true
  rm -rf "$T"
}
trap cleanup EXIT
"$PG_BIN/initdb" -D "$T/data" --auth=trust --username=donna >/dev/null
"$PG_BIN/pg_ctl" -D "$T/data" -l "$T/postgres.log" -o "-h '' -k '$T' -p $PORT" start >/dev/null
"$PG_BIN/createdb" -h "$T" -p "$PORT" -U donna donna_v2_test
export DONNA_TEST_DATABASE_URL="postgresql://donna@/donna_v2_test?host=$T&port=$PORT"
"$PYTHON" -m pytest -q "$@"
