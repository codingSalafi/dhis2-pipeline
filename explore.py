"""First look at a DHIS2 server: places, forms, and one year of coverage."""
import json
import sys
from pathlib import Path

from dhis2_client import Dhis2Client, Dhis2Error

RAW = Path(__file__).parent / "data" / "raw"


def save(name: str, data) -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    (RAW / f"{name}.json").write_text(json.dumps(data, indent=1), encoding="utf-8")


def main() -> None:
    client = Dhis2Client.from_env()
    info = client.get("system/info")
    print(f"Connected to {client.base_url} (DHIS2 {info.get('version')})\n")

    levels = client.get_all("organisationUnitLevels", "level,name")
    units = client.get_all("organisationUnits", "id,name,level,parent[id]")
    save("org_units", units)
    print("PLACES")
    for lv in sorted(levels, key=lambda x: x["level"]):
        count = sum(u["level"] == lv["level"] for u in units)
        print(f"  level {lv['level']}  {lv['name']:<12} {count:>5}")

    datasets = client.get_all("dataSets", "id,name,periodType,dataSetElements~size")
    save("data_sets", datasets)
    print("\nREPORTING FORMS")
    for ds in sorted(datasets, key=lambda x: x["name"]):
        print(f"  {ds['name'][:45]:<46}{ds['periodType']:<12}{ds['dataSetElements']:>4} fields")

    indicators = client.get_all("indicators", "id,name", ["name:ilike:coverage"])
    save("coverage_indicators", indicators)
    print(f"\nCOVERAGE INDICATORS ({len(indicators)})")
    for ind in sorted(indicators, key=lambda x: x["name"]):
        print(f"  {ind['id']}  {ind['name']}")
    if not indicators:
        return

    # One complete calendar year. Some servers reject a range that crosses years.
    year = int(info["serverDate"][:4]) - 1
    children = next(d for d in datasets if d["name"] == "Child Health")
    reporting = f"{children['id']}.REPORTING_RATE"
    dx = ";".join([i["id"] for i in indicators] + [reporting])
    result = client.get("analytics.json", [
        ("dimension", f"dx:{dx}"), ("dimension", "ou:LEVEL-2"), ("dimension", f"pe:{year}"),
    ])
    save(f"coverage_by_district_{year}", result)

    cols = [h["name"] for h in result["headers"]]
    values = {}
    for row in (dict(zip(cols, r)) for r in result["rows"]):
        values[row["ou"], row["dx"]] = float(row["value"])
    ids = {i["name"]: i["id"] for i in indicators}
    shown = [ids["ANC 1 Coverage"], ids["Penta 3 Coverage <1y"],
             ids["Measles Coverage <1y"], reporting]

    print(f"\nCOVERAGE BY DISTRICT, {year} (percent)")
    print(f"  {'':<20}{'ANC 1':>9}{'Penta 3':>9}{'Measles':>9}{'Reported':>10}")
    for d in sorted((u for u in units if u["level"] == 2), key=lambda u: u["name"]):
        cells = [values.get((d["id"], x)) for x in shown]
        if all(c is None for c in cells):
            print(f"  {d['name']:<20}  no data")
            continue
        text = ["-" if c is None else f"{c:.1f}" for c in cells]
        flag = "  <- over 100%" if any(c and c > 100 for c in cells[:3]) else ""
        print(f"  {d['name']:<20}{text[0]:>9}{text[1]:>9}{text[2]:>9}{text[3]:>10}{flag}")


if __name__ == "__main__":
    try:
        main()
    except Dhis2Error as e:
        sys.exit(f"Error: {e}")
