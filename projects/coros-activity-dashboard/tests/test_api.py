"""
Tests for app.py Flask endpoints.

Uses the flask_client fixture (isolated temp DB, env vars set).
Coros API calls are monkeypatched so no real HTTP is made.
"""

import json
import time
import pytest
import db
from tests.conftest import SAMPLE_ACTIVITY, SAMPLE_POINTS


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def seed_activity(with_track=True):
    """Insert one activity (with optional track) into the test DB."""
    db.upsert_activity(SAMPLE_ACTIVITY, track_points=SAMPLE_POINTS if with_track else None)


def get_route_hash():
    routes = db.get_routes()
    return routes[0]["route_hash"] if routes else None


# ---------------------------------------------------------------------------
# 1. GET /api/routes → 200 with list
# ---------------------------------------------------------------------------

def test_get_routes_200(flask_client):
    seed_activity()
    resp = flask_client.get("/api/routes")
    assert resp.status_code == 200
    data = resp.get_json()
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["effort_count"] == 1


# ---------------------------------------------------------------------------
# 2. GET /api/routes/<hash>/efforts → 200 with list
# ---------------------------------------------------------------------------

def test_get_route_efforts_200(flask_client):
    seed_activity()
    route_hash = get_route_hash()
    resp = flask_client.get(f"/api/routes/{route_hash}/efforts")
    assert resp.status_code == 200
    efforts = resp.get_json()
    assert len(efforts) == 1
    assert efforts[0]["id"] == "act-001"


# ---------------------------------------------------------------------------
# 3. GET /api/activities/<id>/track → 200 with points list
# ---------------------------------------------------------------------------

def test_get_track_200(flask_client):
    seed_activity()
    resp = flask_client.get("/api/activities/act-001/track")
    assert resp.status_code == 200
    pts = resp.get_json()
    assert isinstance(pts, list)
    assert len(pts) == 3
    assert "lat" in pts[0]
    assert "dist_m" in pts[0]


# ---------------------------------------------------------------------------
# 4. GET /api/activities/<id>/track → 404 when no track stored
# ---------------------------------------------------------------------------

def test_get_track_404_when_missing(flask_client):
    seed_activity(with_track=False)
    resp = flask_client.get("/api/activities/act-001/track")
    assert resp.status_code == 404


# ---------------------------------------------------------------------------
# 5. POST /api/sync → 200 {status: started}
# ---------------------------------------------------------------------------

def test_post_sync_starts(flask_client, monkeypatch):
    # Patch the sync worker so it completes immediately without hitting Coros
    import app as app_module
    monkeypatch.setattr(app_module, "_sync_state",
                        {"running": False, "progress": "", "error": None, "done": 0, "total": 0})

    def fake_worker(*args):
        pass

    monkeypatch.setattr(app_module, "_sync_worker", fake_worker)

    resp = flask_client.post("/api/sync", json={})
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["status"] == "started"


# ---------------------------------------------------------------------------
# 6. POST /api/sync while already running → 409
# ---------------------------------------------------------------------------

def test_post_sync_conflict(flask_client, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "_sync_state",
                        {"running": True, "progress": "busy", "error": None, "done": 0, "total": 0})
    resp = flask_client.post("/api/sync", json={})
    assert resp.status_code == 409


# ---------------------------------------------------------------------------
# 7. GET /api/sync/status → returns progress dict
# ---------------------------------------------------------------------------

def test_get_sync_status(flask_client, monkeypatch):
    import app as app_module
    expected = {"running": False, "progress": "Done", "error": None, "done": 5, "total": 5}
    monkeypatch.setattr(app_module, "_sync_state", expected)
    resp = flask_client.get("/api/sync/status")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["progress"] == "Done"
    assert body["done"] == 5


# ---------------------------------------------------------------------------
# 8. POST /api/activities/<id>/fetch-track → stores track, returns count
# ---------------------------------------------------------------------------

def test_fetch_track_on_demand(flask_client, monkeypatch):
    seed_activity(with_track=False)

    # Patch CorosClient so no real HTTP happens
    from tests.conftest import SAMPLE_GPX
    import app as app_module

    class FakeClient:
        def download_gpx(self, label_id, sport_type):
            return SAMPLE_GPX

    monkeypatch.setattr(app_module, "_make_client", lambda: FakeClient())

    resp = flask_client.post("/api/activities/act-001/fetch-track")
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["status"] == "ok"
    assert body["points"] == 3

    # Verify it's now stored
    track = db.get_activity_track("act-001")
    assert track is not None
    assert len(track) == 3
