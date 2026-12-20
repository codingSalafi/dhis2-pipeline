"""Fetch one row per clinic per month for a year: reports sent and doses given."""
import sys
import time

from dhis2_client import Dhis2Client, Dhis2Error
from explore import save

CHILD_HEALTH = "BfMAe6Itzgt"
DOSES = ["BCG doses given", "Penta1 doses given", "Penta3 doses given", "Measles doses given"]
REPORTS = ["EXPECTED_REPORTS", "ACTUAL_REPORTS", "ACTUAL_REPORTS_ON_TIME"]


def main(year: int) -> None:
    client = Dhis2Client.from_env()
    elements = client.get_all("dataElements", "id,name", ["name:in:[" + ",".join(DOSES) + "]"])
    if len(elements) != len(DOSES):
        raise Dhis2Error(f"Expected {DOSES}, found {[e['name'] for e in elements]}")
    save("data_elements", elements)

    dx = [e["id"] for e in elements] + [f"{CHILD_HEALTH}.{m}" for m in REPORTS]
    # One request per month keeps each answer small and is gentle on a shared server.
    for month in range(1, 13):
        period = f"{year}{month:02}"
        result = client.get("analytics.json", [
            ("dimension", "dx:" + ";".join(dx)), ("dimension", "ou:LEVEL-4"),
            ("dimension", f"pe:{period}"),
        ])
        save(f"facility_monthly_{period}", result)
        print(f"  {period}  {len(result['rows']):>5} rows")
        time.sleep(0.5)


if __name__ == "__main__":
    try:
        main(int(sys.argv[1]) if len(sys.argv) > 1 else 2025)
    except Dhis2Error as e:
        sys.exit(f"Error: {e}")
