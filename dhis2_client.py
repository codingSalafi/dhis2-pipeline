"""Small read-only client for the DHIS2 Web API."""
import os

import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

INSTANCES_URL = "https://api.im.dhis2.org/instances/public"


class Dhis2Error(RuntimeError):
    pass


def latest_stable_demo() -> str:
    """Demo addresses contain the version number, so look the current one up."""
    r = requests.get(INSTANCES_URL, timeout=30)
    r.raise_for_status()
    for group in r.json():
        for category in group["categories"]:
            if category["label"] == "Stable" and category["instances"]:
                return category["instances"][0]["hostname"]
    raise Dhis2Error("No stable public demo is listed right now.")


class Dhis2Client:
    def __init__(self, base_url: str, username: str, password: str):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()
        self.session.auth = (username, password)
        self.session.headers["Accept"] = "application/json"
        retry = Retry(total=4, backoff_factor=1, status_forcelist=[429, 502, 503, 504])
        self.session.mount("https://", HTTPAdapter(max_retries=retry))

    @classmethod
    def from_env(cls) -> "Dhis2Client":
        load_dotenv()
        username = os.getenv("DHIS2_USERNAME")
        password = os.getenv("DHIS2_PASSWORD")
        if not username or not password:
            raise Dhis2Error("Set DHIS2_USERNAME and DHIS2_PASSWORD in the .env file.")
        return cls(os.getenv("DHIS2_BASE_URL") or latest_stable_demo(), username, password)

    def get(self, path: str, params=None) -> dict:
        r = self.session.get(f"{self.base_url}/api/{path}", params=params,
                             timeout=120, allow_redirects=False)
        if r.status_code == 401 or r.is_redirect:
            raise Dhis2Error("DHIS2 rejected the login. Check the values in .env.")
        if not r.ok:
            raise Dhis2Error(f"GET {path} returned {r.status_code}: {r.text[:300]}")
        return r.json()

    def get_all(self, resource: str, fields: str, filters=()) -> list[dict]:
        """Return every row of a metadata resource, without paging."""
        params = [("fields", fields), ("paging", "false")]
        params += [("filter", f) for f in filters]
        return self.get(f"{resource}.json", params)[resource]
