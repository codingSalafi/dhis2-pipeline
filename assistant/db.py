"""The assistant's only way into the data: one read-only query at a time.

There are two layers of protection, on purpose:
1. check_sql() rejects anything that is not a single SELECT, so the model gets a clear
   error it can fix.
2. The database login itself (assistant/reader.sql) can only read the "marts" tables,
   every transaction is read-only, and queries stop after 5 seconds. Even if a bad query
   slipped past step 1, Postgres would refuse it.
"""
import decimal
import datetime
import os
import re

import psycopg

MAX_ROWS = 200
SOCKET_DIR = os.path.expanduser("~/.local/share/dhis2-pipeline/run")

_FIRST_WORD = re.compile(r"^\s*(select|with)\b", re.IGNORECASE)


class QueryRejected(Exception):
    """The query broke a rule before it reached the database."""


def check_sql(sql: str) -> str:
    """Return the query ready to run, or raise QueryRejected with a reason the model can act on."""
    sql = sql.strip().rstrip(";").strip()
    if not sql:
        raise QueryRejected("The query is empty.")
    if "--" in sql or "/*" in sql:
        raise QueryRejected("Comments are not allowed in queries. Remove them and try again.")
    if ";" in sql:
        raise QueryRejected("Only one statement is allowed. Send a single SELECT.")
    if not _FIRST_WORD.match(sql):
        raise QueryRejected("Only SELECT queries are allowed. This assistant can read data, never change it.")
    return sql


def connect() -> psycopg.Connection:
    return psycopg.connect(dbname="dhis2", user="assistant_reader", host=SOCKET_DIR, port=5433)


def _plain(value):
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, (datetime.date, datetime.datetime)):
        return value.isoformat()
    return value


def run_sql(sql: str) -> dict:
    """Run one checked query. Returns columns, rows (at most MAX_ROWS) and whether rows were cut off."""
    sql = check_sql(sql)
    with connect() as conn:
        with conn.transaction():
            conn.execute("set transaction read only")
            cur = conn.execute(sql)
            rows = cur.fetchmany(MAX_ROWS + 1)
            columns = [c.name for c in cur.description] if cur.description else []
    truncated = len(rows) > MAX_ROWS
    return {
        "columns": columns,
        "rows": [[_plain(v) for v in row] for row in rows[:MAX_ROWS]],
        "row_count": min(len(rows), MAX_ROWS),
        "truncated": truncated,
    }
