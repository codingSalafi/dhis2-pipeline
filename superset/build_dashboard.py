"""Build (or rebuild) the project's Superset dashboard. Safe to run again: it updates, never duplicates."""
import json
import os
from pathlib import Path

import requests

URL = "http://127.0.0.1:8088"
HOME = Path.home() / ".local/share/dhis2-pipeline"
TITLE = "Child vaccination: coverage and trust"
SLUG = "child-vaccination"

s = requests.Session()


def call(method: str, path: str, **kw):
    r = s.request(method, f"{URL}/api/v1{path}", timeout=60, **kw)
    if not r.ok:
        raise SystemExit(f"{method} {path} failed ({r.status_code}): {r.text[:600]}")
    return r.json()


def login() -> None:
    password = (HOME / "superset/admin_password").read_text().strip()
    token = call("POST", "/security/login",
                 json={"username": "admin", "password": password, "provider": "db"})["access_token"]
    s.headers["Authorization"] = f"Bearer {token}"
    s.headers["X-CSRFToken"] = call("GET", "/security/csrf_token/")["result"]
    s.headers["Referer"] = URL


def save(kind: str, name_field: str, name: str, body: dict, create_only: tuple = ()) -> int:
    """Create the thing, or update the one that already has this name."""
    q = f"(filters:!((col:{name_field},opr:eq,value:'{name}')),page_size:100)"
    found = [x for x in call("GET", f"/{kind}/", params={"q": q})["result"] if x[name_field] == name]
    if found:
        item_id = found[0]["id"]
        call("PUT", f"/{kind}/{item_id}", json={k: v for k, v in body.items() if k not in create_only})
        return item_id
    return call("POST", f"/{kind}/", json=body)["id"]


def dataset(db_id: int, table: str, labels: dict) -> int:
    ds = save("dataset", "table_name", table,
              {"database": db_id, "schema": "marts", "table_name": table},
              create_only=("database", "schema", "table_name"))
    call("PUT", f"/dataset/{ds}/refresh")   # pick up any columns dbt added
    cols = call("GET", f"/dataset/{ds}")["result"]["columns"]
    keep = ("id", "column_name", "verbose_name", "type", "is_dttm", "filterable", "groupby", "is_active")
    for c in cols:
        c["verbose_name"] = labels.get(c["column_name"], c["verbose_name"])
    call("PUT", f"/dataset/{ds}", json={"columns": [{k: c.get(k) for k in keep} for c in cols]})
    return ds


def total(column: str, label: str) -> dict:
    return {"expressionType": "SIMPLE", "column": {"column_name": column}, "aggregate": "SUM",
            "label": label, "hasCustomLabel": True}


def where(column: str, op: str, op_id: str, value) -> dict:
    return {"expressionType": "SIMPLE", "clause": "WHERE", "subject": column,
            "operator": op, "operatorId": op_id, "comparator": value}


COUNT = {"expressionType": "SQL", "sqlExpression": "COUNT(*)", "label": "Clinics", "hasCustomLabel": True}


def main() -> None:
    login()
    db = save("database", "database_name", "DHIS2 pipeline (read only)", {
        "database_name": "DHIS2 pipeline (read only)",
        "sqlalchemy_uri": f"postgresql+psycopg2://superset_reader@/dhis2?host={HOME}/run&port=5433",
        "expose_in_sqllab": True,
    })
    clinics = dataset(db, "fct_facility_quality", {"district_name": "District"})
    districts = dataset(db, "fct_district_quality", {
        "district_name": "District", "measles_coverage_pct": "Measles coverage %",
        "forms_received_pct": "Forms received %", "pct_clinics_with_numbers": "Clinics with dose numbers %",
    })
    followup = dataset(db, "fct_clinic_followup", {
        "district_name": "District", "facility_name": "Clinic", "priority": "Priority",
        "reasons": "Why follow up", "trust_score": "Trust score",
    })

    dash = save("dashboard", "slug", SLUG,
                {"dashboard_title": TITLE, "slug": SLUG, "published": True})

    def chart(name: str, viz: str, ds: int, params: dict) -> int:
        params = {"viz_type": viz, "datasource": f"{ds}__table", "adhoc_filters": [], **params}
        return save("chart", "slice_name", name, {
            "slice_name": name, "viz_type": viz, "datasource_id": ds, "datasource_type": "table",
            "params": json.dumps(params), "dashboards": [dash],
        })

    def number(name: str, ds: int, note: str, filters: list) -> int:
        return chart(name, "big_number_total", ds, {
            "metric": COUNT, "adhoc_filters": filters, "y_axis_format": ",d", "subtitle": note})

    headline = [
        number("Clinics checked", clinics, "expected to report child health in 2025", []),
        number("Clinics with dose numbers", clinics, "the only ones we can score",
               [where("trust_label", "!=", "NOT_EQUALS", "No numbers")]),
        number("Clinics whose numbers look wrong", followup, "call these first",
               [where("priority", "==", "EQUALS", 1)]),
    ]
    missed = chart("Measles coverage and how much reporting is behind it", "table", districts, {
        "query_mode": "raw",
        "all_columns": ["district_name", "measles_coverage_pct", "forms_received_pct", "pct_clinics_with_numbers"],
        "order_by_cols": ['["measles_coverage_pct", true]'], "row_limit": 50, "show_cell_bars": True,
        "column_config": {c: {"d3NumberFormat": ".1f"} for c in
                          ("measles_coverage_pct", "forms_received_pct", "pct_clinics_with_numbers")},
    })
    trust = chart("Clinics by trust label", "echarts_timeseries_bar", districts, {
        "x_axis": "district_name", "x_axis_force_categorical": True, "x_axis_sort": "district_name",
        "x_axis_sort_asc": False, "groupby": [], "orientation": "horizontal", "stack": "Stack",
        "metrics": [total("high_clinics", "High"), total("medium_clinics", "Medium"),
                    total("low_clinics", "Low"), total("no_number_clinics", "No numbers")],
        "show_legend": True, "legendOrientation": "top", "row_limit": 100, "rich_tooltip": True,
        "sort_series_type": "sum", "sort_series_ascending": False, "truncateYAxis": False,
    })
    calls = chart("Clinics to follow up", "table", followup, {
        "query_mode": "raw",
        "all_columns": ["priority", "facility_name", "district_name", "reasons", "trust_score"],
        "order_by_cols": ['["priority", true]', '["facility_name", true]'],
        "row_limit": 1000, "page_length": 10, "include_search": True, "show_cell_bars": False,
    })

    # Lay the page out: 12 columns wide, rows from top to bottom.
    layout = {"DASHBOARD_VERSION_KEY": "v2",
              "ROOT_ID": {"type": "ROOT", "id": "ROOT_ID", "children": ["GRID_ID"]},
              "GRID_ID": {"type": "GRID", "id": "GRID_ID", "children": [], "parents": ["ROOT_ID"]},
              "HEADER_ID": {"type": "HEADER", "id": "HEADER_ID", "meta": {"text": TITLE}}}

    def row(*items) -> None:
        rid = f"ROW-{len(layout['GRID_ID']['children']) + 1}"
        layout["GRID_ID"]["children"].append(rid)
        layout[rid] = {"type": "ROW", "id": rid, "children": [], "parents": ["ROOT_ID", "GRID_ID"],
                       "meta": {"background": "BACKGROUND_TRANSPARENT"}}
        for i, (kind, content, width, height) in enumerate(items):
            cid = f"{kind}-{rid}-{i}"
            meta = {"width": width, "height": height}
            meta |= {"chartId": content} if kind == "CHART" else {"code": content}
            layout[rid]["children"].append(cid)
            layout[cid] = {"type": kind, "id": cid, "children": [], "meta": meta,
                           "parents": ["ROOT_ID", "GRID_ID", rid]}

    row(("MARKDOWN", "**Demo data, not real results.** These are sample numbers for Sierra Leone from the public "
         "DHIS2 demo server, for 2025. Some contain mistakes.", 12, 8))
    row(*[("CHART", c, 4, 18) for c in headline])
    row(("MARKDOWN", "### Where are children being missed, and can we trust it?\n"
         "Low coverage with few reporting clinics may be missing paperwork, not missed children.", 12, 14))
    row(("CHART", missed, 6, 70), ("CHART", trust, 6, 70))
    row(("MARKDOWN", "### Who should we call?\n"
         "Priority 1: numbers look wrong. Priority 2: sent very few forms, or none. Priority 3: forms arrive without dose numbers.",
         12, 14))
    row(("CHART", calls, 12, 60))

    metadata = {
        "label_colors": {"High": "#2a78b8", "Medium": "#e9a23b", "Low": "#c2452d", "No numbers": "#c4cad3"},
        "native_filter_configuration": [{
            "id": "NATIVE_FILTER-district", "name": "District", "type": "NATIVE_FILTER", "filterType": "filter_select",
            "targets": [{"datasetId": districts, "column": {"name": "district_name"}}],
            "controlValues": {"multiSelect": True, "enableEmptyFilter": False, "searchAllOptions": False,
                              "inverseSelection": False, "defaultToFirstItem": False},
            "defaultDataMask": {"extraFormData": {}, "filterState": {}, "ownState": {}},
            "cascadeParentIds": [], "scope": {"rootPath": ["ROOT_ID"], "excluded": []},
            "description": "Pick districts to change every chart on the page",
        }],
        "cross_filters_enabled": True,
    }
    call("PUT", f"/dashboard/{dash}", json={
        "position_json": json.dumps(layout), "json_metadata": json.dumps(metadata)})
    print(f"Dashboard ready: http://localhost:8088/superset/dashboard/{SLUG}/")


if __name__ == "__main__":
    main()
