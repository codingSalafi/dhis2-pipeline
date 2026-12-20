"""Load the saved DHIS2 files into Postgres, unchanged. Safe to run many times."""
import json
import os
from pathlib import Path

import psycopg

HERE = Path(__file__).parent
RAW = HERE / "data" / "raw"
DEFAULT_DB = f"host={Path.home()}/.local/share/dhis2-pipeline/run port=5433 dbname=dhis2"


def read(name: str):
    return json.loads((RAW / f"{name}.json").read_text(encoding="utf-8"))


def upsert(cur, table: str, columns: list[str], key: list[str], rows: list[tuple]) -> None:
    """Insert new rows; if the key already exists, update that row instead."""
    updates = [f"{c} = excluded.{c}" for c in columns if c not in key]
    cur.executemany(
        f"insert into {table} ({', '.join(columns)}) "
        f"values ({', '.join(['%s'] * len(columns))}) "
        f"on conflict ({', '.join(key)}) do update set "
        f"{', '.join(updates + ['loaded_at = now()'])}",
        rows,
    )
    print(f"  {table:<24}{len(rows):>6} rows")


def main() -> None:
    # Everything below is one transaction: either all of it is saved or none of it.
    with psycopg.connect(os.getenv("DATABASE_URL", DEFAULT_DB)) as conn, conn.cursor() as cur:
        for script in sorted((HERE / "sql").glob("*.sql")):
            cur.execute(script.read_text(encoding="utf-8"))
        print("Loading")
        upsert(cur, "raw.org_units", ["id", "name", "level", "parent_id"], ["id"],
               [(u["id"], u["name"], u["level"], u.get("parent", {}).get("id"))
                for u in read("org_units")])
        upsert(cur, "raw.data_sets", ["id", "name", "period_type", "field_count"], ["id"],
               [(d["id"], d["name"], d["periodType"], d["dataSetElements"])
                for d in read("data_sets")])
        upsert(cur, "raw.indicators", ["id", "name"], ["id"],
               [(i["id"], i["name"]) for i in read("coverage_indicators")])
        upsert(cur, "raw.data_elements", ["id", "name"], ["id"],
               [(e["id"], e["name"]) for e in read("data_elements")])

        values = []
        # Yearly district coverage and monthly clinic figures share one shape: what, where, when, value.
        for path in sorted([*RAW.glob("coverage_by_district_*.json"), *RAW.glob("facility_monthly_*.json")]):
            result = read(path.stem)
            cols = [h["name"] for h in result["headers"]]
            for row in (dict(zip(cols, r)) for r in result["rows"]):
                values.append((row["dx"], row["ou"], row["pe"], row["value"]))
        upsert(cur, "raw.analytics_values", ["dx_id", "org_unit_id", "period", "value"],
               ["dx_id", "org_unit_id", "period"], values)


if __name__ == "__main__":
    main()
