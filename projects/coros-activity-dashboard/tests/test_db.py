"""
Tests for db.py

Uses a temporary SQLite file via the tmp_db fixture so the real
data/activities.db is never touched.
"""

import pytest
import db
from tests.conftest import SAMPLE_ACTIVITY, SAMPLE_POINTS


# ---------------------------------------------------------------------------
# 1. upsert_activity stores all metadata fields
# ---------------------------------------------------------------------------

def test_upsert_stores_metadata(tmp_db):
    db.upsert_activity(SAMPLE_ACTIVITY)
    meta = db.get_activity_meta("act-001")
    assert meta is not None
    assert meta["name"] == "Morning Run"
    assert meta["sport_type"] == 100
    assert meta["date"] == 20240115
    assert meta["total_distance"] == pytest.approx(8046)
    assert meta["avg_hr"] == 145
    assert meta["calories"] == 650


# ---------------------------------------------------------------------------
# 2. upsert_activity with track → has_track = 1
# ---------------------------------------------------------------------------

def test_upsert_with_track_sets_has_track(tmp_db):
    db.upsert_activity(SAMPLE_ACTIVITY, track_points=SAMPLE_POINTS)
    meta = db.get_activity_meta("act-001")
    assert meta["has_track"] == 1


# ---------------------------------------------------------------------------
# 3. activity_exists: False before insert, True after
# ---------------------------------------------------------------------------

def test_activity_exists(tmp_db):
    assert db.activity_exists("act-001") is False
    db.upsert_activity(SAMPLE_ACTIVITY)
    assert db.activity_exists("act-001") is True


# ---------------------------------------------------------------------------
# 4. compute_route_hash: same track → same hash
# ---------------------------------------------------------------------------

def test_route_hash_same_track(tmp_db):
    h1 = db.compute_route_hash(SAMPLE_POINTS, total_distance=8046)
    h2 = db.compute_route_hash(SAMPLE_POINTS, total_distance=8046)
    assert h1 == h2
    assert h1 is not None


# ---------------------------------------------------------------------------
# 5. compute_route_hash: different start → different hash
# ---------------------------------------------------------------------------

def test_route_hash_different_start(tmp_db):
    shifted = [
        {**p, "lat": p["lat"] + 1.0}  # 1° lat shift ≈ 111 km
        for p in SAMPLE_POINTS
    ]
    h_orig = db.compute_route_hash(SAMPLE_POINTS, total_distance=8046)
    h_shift = db.compute_route_hash(shifted, total_distance=8046)
    assert h_orig != h_shift


# ---------------------------------------------------------------------------
# 6. compute_route_hash: same start/mid, different distance bucket → different
# ---------------------------------------------------------------------------

def test_route_hash_different_distance_bucket(tmp_db):
    h_short = db.compute_route_hash(SAMPLE_POINTS, total_distance=5000)
    h_long = db.compute_route_hash(SAMPLE_POINTS, total_distance=15000)
    assert h_short != h_long


# ---------------------------------------------------------------------------
# 7. get_routes groups multiple activities under one route_hash
# ---------------------------------------------------------------------------

def test_get_routes_groups_correctly(tmp_db):
    act2 = {**SAMPLE_ACTIVITY, "labelId": "act-002", "totalTime": 3500}
    db.upsert_activity(SAMPLE_ACTIVITY, track_points=SAMPLE_POINTS)
    db.upsert_activity(act2, track_points=SAMPLE_POINTS)

    routes = db.get_routes()
    assert len(routes) == 1
    assert routes[0]["effort_count"] == 2


# ---------------------------------------------------------------------------
# 8. get_route_efforts returns efforts sorted by date descending
# ---------------------------------------------------------------------------

def test_get_route_efforts_sorted_date_desc(tmp_db):
    act_old = {**SAMPLE_ACTIVITY, "labelId": "act-old", "date": 20230101}
    act_new = {**SAMPLE_ACTIVITY, "labelId": "act-new", "date": 20240601}

    db.upsert_activity(act_old, track_points=SAMPLE_POINTS)
    db.upsert_activity(act_new, track_points=SAMPLE_POINTS)

    routes = db.get_routes()
    assert len(routes) == 1
    efforts = db.get_route_efforts(routes[0]["route_hash"])
    assert efforts[0]["id"] == "act-new"
    assert efforts[1]["id"] == "act-old"


# ---------------------------------------------------------------------------
# 9. update_track sets has_track and route_hash on an existing row
# ---------------------------------------------------------------------------

def test_update_track(tmp_db):
    db.upsert_activity(SAMPLE_ACTIVITY)  # no track yet
    meta = db.get_activity_meta("act-001")
    assert meta["has_track"] == 0

    db.update_track("act-001", SAMPLE_POINTS)
    meta = db.get_activity_meta("act-001")
    assert meta["has_track"] == 1
    assert meta["route_hash"] is not None


# ---------------------------------------------------------------------------
# 10. get_activity_track round-trips the points JSON
# ---------------------------------------------------------------------------

def test_get_activity_track_roundtrip(tmp_db):
    db.upsert_activity(SAMPLE_ACTIVITY, track_points=SAMPLE_POINTS)
    result = db.get_activity_track("act-001")
    assert result is not None
    assert len(result) == len(SAMPLE_POINTS)
    assert result[0]["lat"] == pytest.approx(SAMPLE_POINTS[0]["lat"])
    assert result[2]["hr"] == SAMPLE_POINTS[2]["hr"]
