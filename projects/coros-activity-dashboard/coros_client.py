"""
Coros Training Hub API client.

Uses the unofficial Training Hub API (reverse-engineered from the web app).
All endpoints subject to change without notice.

Auth: email + MD5(password) → accessToken (valid 24h).
Token is cached in ~/.coros_token to avoid repeated logins.
"""

import hashlib
import json
import os
import time

import requests

REGIONS = {
    "us": "https://teamapi.coros.com",
    "eu": "https://teameuapi.coros.com",
    "cn": "https://teamcnapi.coros.com",
}

# Outdoor sport types that have GPS tracks
GPS_SPORT_TYPES = {
    100,   # Running
    102,   # Trail Running
    103,   # Track Running
    104,   # Hiking
    200,   # Road Bike
    203,   # Gravel Bike
    204,   # MTB
    301,   # Open Water Swim
    900,   # Walking
    9807,  # Bike Commute
}

SPORT_NAMES = {
    100: "Running",
    102: "Trail Running",
    103: "Track Running",
    104: "Hiking",
    200: "Road Bike",
    201: "Indoor Cycling",
    203: "Gravel Bike",
    204: "MTB",
    300: "Pool Swim",
    301: "Open Water",
    400: "Cardio",
    402: "Strength",
    403: "Yoga",
    900: "Walking",
    9807: "Bike Commute",
    10001: "Multisport",
}

TOKEN_FILE = os.path.expanduser("~/.coros_token")
TOKEN_TTL = 23 * 3600  # 23 hours (API token lasts 24h)


class CorosAPIError(Exception):
    pass


class CorosClient:
    def __init__(self, email: str, password: str, region: str = "us"):
        if region not in REGIONS:
            raise ValueError(f"Region must be one of: {list(REGIONS)}")
        self.email = email
        self.password = password
        self.base_url = REGIONS[region]
        self.token: str | None = None
        self.user_id: str | None = None
        self._load_cached_token()

    # ------------------------------------------------------------------
    # Auth
    # ------------------------------------------------------------------

    def _load_cached_token(self):
        try:
            if os.path.exists(TOKEN_FILE):
                with open(TOKEN_FILE) as f:
                    data = json.load(f)
                if time.time() < data.get("expires_at", 0):
                    self.token = data["token"]
                    self.user_id = data["user_id"]
        except Exception:
            pass  # ignore corrupt cache

    def _save_token(self):
        try:
            with open(TOKEN_FILE, "w") as f:
                json.dump(
                    {
                        "token": self.token,
                        "user_id": self.user_id,
                        "expires_at": time.time() + TOKEN_TTL,
                    },
                    f,
                )
            os.chmod(TOKEN_FILE, 0o600)
        except Exception:
            pass

    def login(self):
        """Authenticate and cache the access token."""
        pwd_hash = hashlib.md5(self.password.encode()).hexdigest()
        resp = requests.post(
            f"{self.base_url}/account/login",
            json={"account": self.email, "accountType": 2, "pwd": pwd_hash},
            headers={"User-Agent": "Mozilla/5.0", "Content-Type": "application/json"},
            timeout=30,
        )
        resp.raise_for_status()
        body = resp.json()
        if body.get("result") != "0000":
            raise CorosAPIError(f"Login failed: {body.get('message', body)}")
        self.token = body["data"]["accessToken"]
        self.user_id = body["data"]["userId"]
        self._save_token()

    def _ensure_auth(self):
        if not self.token:
            self.login()

    def _headers(self) -> dict:
        return {
            "accessToken": self.token,
            "yfheader": json.dumps({"userId": self.user_id}),
            "User-Agent": "Mozilla/5.0",
        }

    def _get(self, path: str, params: dict | None = None) -> dict:
        self._ensure_auth()
        resp = requests.get(
            f"{self.base_url}{path}",
            params=params,
            headers=self._headers(),
            timeout=30,
        )
        resp.raise_for_status()
        body = resp.json()
        if body.get("result") == "1001":  # token expired
            self.token = None
            self.login()
            return self._get(path, params)
        if body.get("result") != "0000":
            raise CorosAPIError(f"API error on {path}: {body.get('message', body)}")
        return body

    def _post_form(self, path: str, data: dict) -> dict:
        self._ensure_auth()
        resp = requests.post(
            f"{self.base_url}{path}",
            data=data,
            headers={
                "accessToken": self.token,
                "yfheader": json.dumps({"userId": self.user_id}),
                "User-Agent": "Mozilla/5.0",
            },
            timeout=30,
        )
        resp.raise_for_status()
        body = resp.json()
        if body.get("result") == "1001":
            self.token = None
            self.login()
            return self._post_form(path, data)
        if body.get("result") != "0000":
            raise CorosAPIError(f"API error on {path}: {body.get('message', body)}")
        return body

    # ------------------------------------------------------------------
    # Activity list
    # ------------------------------------------------------------------

    def list_activities(
        self,
        start_day: str | None = None,
        end_day: str | None = None,
        sport_types: list[int] | None = None,
    ) -> list[dict]:
        """
        Return all activities in the given date range.

        start_day / end_day: 'YYYYMMDD' strings (optional).
        sport_types: list of sport type ints to filter (optional).
        """
        all_activities: list[dict] = []
        page = 1
        while True:
            params: dict = {"size": 200, "pageNumber": page}
            if start_day:
                params["startDay"] = start_day
            if end_day:
                params["endDay"] = end_day
            if sport_types:
                params["modeList"] = ",".join(str(s) for s in sport_types)

            body = self._get("/activity/query", params)
            data = body["data"]
            all_activities.extend(data.get("dataList") or [])
            if page >= data.get("totalPage", 1):
                break
            page += 1

        return all_activities

    # ------------------------------------------------------------------
    # GPS track download
    # ------------------------------------------------------------------

    def get_gpx_download_url(self, label_id: str, sport_type: int) -> str:
        """Return a pre-signed URL for the GPX file of this activity."""
        self._ensure_auth()
        # This endpoint uses POST with query params (no body)
        resp = requests.post(
            f"{self.base_url}/activity/detail/download",
            params={"labelId": label_id, "sportType": sport_type, "fileType": 1},
            headers=self._headers(),
            timeout=30,
        )
        resp.raise_for_status()
        body = resp.json()
        if body.get("result") != "0000":
            raise CorosAPIError(
                f"Download URL failed for {label_id}: {body.get('message', body)}"
            )
        return body["data"]["fileUrl"]

    def download_gpx(self, label_id: str, sport_type: int) -> str:
        """Download and return GPX file content as a string."""
        url = self.get_gpx_download_url(label_id, sport_type)
        resp = requests.get(url, timeout=60)
        resp.raise_for_status()
        return resp.text

    # ------------------------------------------------------------------
    # Activity detail (metadata only — no GPS)
    # ------------------------------------------------------------------

    def get_activity_detail(self, label_id: str, sport_type: int) -> dict:
        body = self._post_form(
            "/activity/detail/query",
            {"labelId": label_id, "userId": self.user_id, "sportType": sport_type},
        )
        detail = body["data"]
        # Strip large time-series arrays we don't use
        detail.pop("graphList", None)
        detail.pop("frequencyList", None)
        detail.pop("gpsLightDuration", None)
        return detail
