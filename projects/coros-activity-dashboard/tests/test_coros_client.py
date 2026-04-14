"""
Tests for coros_client.py

All HTTP is intercepted by the `responses` library so no real network calls
are made. Token caching is disabled by pointing TOKEN_FILE at a temp path.
"""

import hashlib
import json
import os

import pytest
import responses as resp_lib

import coros_client
from coros_client import CorosClient, CorosAPIError

BASE_URL = "https://teamapi.coros.com"

LOGIN_URL = f"{BASE_URL}/account/login"
ACTIVITY_URL = f"{BASE_URL}/activity/query"
DOWNLOAD_URL = f"{BASE_URL}/activity/detail/download"


def _ok(data: dict) -> dict:
    return {"result": "0000", "apiCode": "0000", "message": "OK", "data": data}


def _err(msg: str) -> dict:
    return {"result": "1002", "apiCode": "1002", "message": msg, "data": {}}


def make_client(tmp_path, monkeypatch) -> CorosClient:
    """Return a CorosClient whose token cache is in a temp dir (no ~/.coros_token pollution)."""
    token_file = str(tmp_path / "token.json")
    monkeypatch.setattr(coros_client, "TOKEN_FILE", token_file)
    return CorosClient("user@example.com", "secret", region="us")


# ---------------------------------------------------------------------------
# 1. login() sends MD5-hashed password
# ---------------------------------------------------------------------------

@resp_lib.activate
def test_login_sends_md5_password(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)

    resp_lib.add(
        resp_lib.POST, LOGIN_URL,
        json=_ok({"accessToken": "tok123", "userId": "u42"}),
        status=200,
    )

    client.login()

    assert len(resp_lib.calls) == 1
    body = json.loads(resp_lib.calls[0].request.body)
    expected_hash = hashlib.md5("secret".encode()).hexdigest()
    assert body["pwd"] == expected_hash
    assert body["account"] == "user@example.com"
    assert body["accountType"] == 2


# ---------------------------------------------------------------------------
# 2. login() raises CorosAPIError on non-0000 result
# ---------------------------------------------------------------------------

@resp_lib.activate
def test_login_raises_on_error(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)

    resp_lib.add(
        resp_lib.POST, LOGIN_URL,
        json=_err("Invalid credentials"),
        status=200,
    )

    with pytest.raises(CorosAPIError, match="Login failed"):
        client.login()


# ---------------------------------------------------------------------------
# 3. list_activities() paginates — fetches all pages
# ---------------------------------------------------------------------------

@resp_lib.activate
def test_list_activities_paginates(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    # Pre-set token so login isn't called
    client.token = "tok123"
    client.user_id = "u42"

    # Two pages, 2 activities each
    page1 = _ok({"count": 4, "totalPage": 2, "pageNumber": 1,
                 "dataList": [{"labelId": "a1"}, {"labelId": "a2"}]})
    page2 = _ok({"count": 4, "totalPage": 2, "pageNumber": 2,
                 "dataList": [{"labelId": "a3"}, {"labelId": "a4"}]})

    resp_lib.add(resp_lib.GET, ACTIVITY_URL, json=page1, status=200)
    resp_lib.add(resp_lib.GET, ACTIVITY_URL, json=page2, status=200)

    activities = client.list_activities()

    assert len(activities) == 4
    assert [a["labelId"] for a in activities] == ["a1", "a2", "a3", "a4"]
    assert len(resp_lib.calls) == 2


# ---------------------------------------------------------------------------
# 4. list_activities() with date range sends correct query params
# ---------------------------------------------------------------------------

@resp_lib.activate
def test_list_activities_date_range(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    client.token = "tok123"
    client.user_id = "u42"

    resp_lib.add(
        resp_lib.GET, ACTIVITY_URL,
        json=_ok({"count": 0, "totalPage": 1, "pageNumber": 1, "dataList": []}),
        status=200,
    )

    client.list_activities(start_day="20240101", end_day="20240131")

    from urllib.parse import parse_qs, urlparse
    url = resp_lib.calls[0].request.url
    qs = parse_qs(urlparse(url).query)
    assert qs["startDay"] == ["20240101"]
    assert qs["endDay"] == ["20240131"]


# ---------------------------------------------------------------------------
# 5. get_gpx_download_url() constructs correct POST query params
# ---------------------------------------------------------------------------

@resp_lib.activate
def test_get_gpx_download_url(tmp_path, monkeypatch):
    client = make_client(tmp_path, monkeypatch)
    client.token = "tok123"
    client.user_id = "u42"

    resp_lib.add(
        resp_lib.POST, DOWNLOAD_URL,
        json=_ok({"fileUrl": "https://cdn.example.com/act-001.gpx"}),
        status=200,
    )

    url = client.get_gpx_download_url("act-001", sport_type=100)

    assert url == "https://cdn.example.com/act-001.gpx"
    from urllib.parse import parse_qs, urlparse
    qs = parse_qs(urlparse(resp_lib.calls[0].request.url).query)
    assert qs["labelId"] == ["act-001"]
    assert qs["sportType"] == ["100"]
    assert qs["fileType"] == ["1"]  # GPX
