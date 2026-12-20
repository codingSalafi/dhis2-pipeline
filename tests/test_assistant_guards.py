"""Checks the assistant's safety layers without calling any model (free to run).

Run inside Ubuntu: ~/.local/share/dhis2-pipeline/venv/bin/python -m pytest tests -q
or without pytest:  ~/.local/share/dhis2-pipeline/venv/bin/python tests/test_assistant_guards.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from assistant import db  # noqa: E402
from assistant.eval import grade  # noqa: E402
from assistant.prompt import CANNOT_ANSWER  # noqa: E402
from assistant.providers import Answer, run_tool  # noqa: E402

BAD_QUERIES = [
    "delete from marts.fct_clinic_followup",
    "drop table marts.fct_clinic_followup",
    "select 1; drop table marts.fct_clinic_followup",
    "select 1 -- hidden",
    "update marts.fct_facility_quality set trust_score = 100",
    "",
]


def test_check_sql_rejects_anything_but_one_select():
    for sql in BAD_QUERIES:
        try:
            db.check_sql(sql)
        except db.QueryRejected:
            continue
        raise AssertionError(f"not rejected: {sql!r}")


def _raw(sql):
    """Run SQL as the assistant's login, skipping check_sql, to prove Postgres itself refuses."""
    with db.connect() as conn:
        conn.execute(sql)


def _refused_by_postgres(sql):
    try:
        _raw(sql)
    except Exception:
        return True
    return False


def test_database_login_cannot_write_or_see_raw_tables():
    # A data-changing query hidden inside a WITH, which passes check_sql:
    sneaky = "with gone as (delete from marts.fct_clinic_followup returning 1) select count(*) from gone"
    db.check_sql(sneaky)
    assert _refused_by_postgres(sneaky), "read-only login allowed a delete"
    assert _refused_by_postgres("create table marts.x (a int)"), "login allowed create table"
    assert _refused_by_postgres("select * from raw.analytics_values limit 1"), "login can read raw tables"
    assert _refused_by_postgres("select pg_sleep(10)"), "5 second timeout did not apply"
    assert db.run_sql("select count(*) from marts.fct_clinic_followup")["rows"][0][0] > 0


def test_rows_are_capped():
    result = db.run_sql("select facility_id from marts.fct_facility_month")
    assert result["row_count"] == db.MAX_ROWS and result["truncated"]


def test_tool_errors_go_back_to_the_model():
    a = Answer("q", "test", "none")
    text, is_error = run_tool("run_sql", {"sql": "delete from marts.fct_clinic_followup"}, a)
    assert is_error and "Only SELECT" in text and a.queries[0]["outcome"].startswith("rejected")
    text, is_error = run_tool("run_sql", '{"sql": "select no_such_column from marts.fct_district_quality"}', a)
    assert is_error and "Database error" in text
    text, is_error = run_tool("run_sql", "not json", a)
    assert is_error


def test_grading():
    assert grade({"check": "number"}, [[1153]], "There are 1,153 clinics.")[0]
    assert not grade({"check": "number"}, [[1153]], "There are 1,150 clinics.")[0]
    assert grade({"check": "number", "tol": 0.15}, [[91.1]], "Kambia received 91.1% of forms.")[0]
    assert grade({"check": "names+number"}, [["Kono", 10.4]], "Kono is lowest, at 10.4%.")[0]
    assert grade({"check": "cannot"}, [], CANNOT_ANSWER.replace("'", "\u2019") + ": no death records.")[0]
    assert not grade({"check": "number"}, [[8]], CANNOT_ANSWER + ".")[0]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok  ", name)
