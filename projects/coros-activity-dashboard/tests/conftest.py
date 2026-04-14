"""
Shared pytest fixtures for the Coros Activity Dashboard test suite.
"""

import os
import sys
import tempfile

import pytest

# Make project root importable
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import db as db_module


# ---------------------------------------------------------------------------
# Minimal sample GPX (standard Garmin TrackPoint Extension format)
# Three points forming a short straight line, with ele/time/HR/cadence
# ---------------------------------------------------------------------------

SAMPLE_GPX = """\
<?xml version="1.0" encoding="UTF-8"?>
<gpx xmlns="http://www.topografix.com/GPX/1/1"
     xmlns:gpxtpx="http://www.garmin.com/xmlschemas/TrackPointExtension/v1"
     version="1.1">
  <trk>
    <trkseg>
      <trkpt lat="51.500000" lon="-0.100000">
        <ele>10.0</ele>
        <time>2024-01-15T08:00:00Z</time>
        <extensions>
          <gpxtpx:TrackPointExtension>
            <gpxtpx:hr>140</gpxtpx:hr>
            <gpxtpx:cad>85</gpxtpx:cad>
          </gpxtpx:TrackPointExtension>
        </extensions>
      </trkpt>
      <trkpt lat="51.500500" lon="-0.100000">
        <ele>12.0</ele>
        <time>2024-01-15T08:01:00Z</time>
        <extensions>
          <gpxtpx:TrackPointExtension>
            <gpxtpx:hr>145</gpxtpx:hr>
            <gpxtpx:cad>87</gpxtpx:cad>
          </gpxtpx:TrackPointExtension>
        </extensions>
      </trkpt>
      <trkpt lat="51.501000" lon="-0.100000">
        <ele>15.0</ele>
        <time>2024-01-15T08:02:00Z</time>
        <extensions>
          <gpxtpx:TrackPointExtension>
            <gpxtpx:hr>150</gpxtpx:hr>
            <gpxtpx:cad>88</gpxtpx:cad>
          </gpxtpx:TrackPointExtension>
        </extensions>
      </trkpt>
    </trkseg>
  </trk>
</gpx>
"""

# Three points ~55 m apart (0.0005° lat ≈ 55 m), total ~110 m
SAMPLE_POINTS = [
    {"lat": 51.500000, "lon": -0.100000, "ele": 10.0,
     "time": "2024-01-15T08:00:00Z", "hr": 140, "cad": 85, "dist_m": 0.0},
    {"lat": 51.500500, "lon": -0.100000, "ele": 12.0,
     "time": "2024-01-15T08:01:00Z", "hr": 145, "cad": 87, "dist_m": 55.66},
    {"lat": 51.501000, "lon": -0.100000, "ele": 15.0,
     "time": "2024-01-15T08:02:00Z", "hr": 150, "cad": 88, "dist_m": 111.32},
]


# ---------------------------------------------------------------------------
# Temporary SQLite database
# ---------------------------------------------------------------------------

@pytest.fixture
def tmp_db(tmp_path, monkeypatch):
    """Redirect the db module to a fresh temporary SQLite file."""
    db_file = str(tmp_path / "test.db")
    monkeypatch.setattr(db_module, "DB_PATH", db_file)
    db_module.init_db()
    yield db_file


# ---------------------------------------------------------------------------
# Minimal activity dict (mirrors Coros API response shape)
# ---------------------------------------------------------------------------

SAMPLE_ACTIVITY = {
    "labelId": "act-001",
    "name": "Morning Run",
    "sportType": 100,
    "date": 20240115,
    "startTime": "2024-01-15T08:00:00Z",
    "totalTime": 3600,
    "totalDistance": 8046,   # ~5 miles in metres
    "avgHr": 145,
    "maxHr": 172,
    "totalAscent": 50.0,
    "calorie": 650,
    "trainingLoad": 85,
}


# ---------------------------------------------------------------------------
# Flask test client
# ---------------------------------------------------------------------------

@pytest.fixture
def flask_client(tmp_db, monkeypatch):
    """Flask test client with an isolated temp DB and env vars set."""
    monkeypatch.setenv("COROS_EMAIL", "test@example.com")
    monkeypatch.setenv("COROS_PASSWORD", "secret")
    monkeypatch.setenv("COROS_REGION", "us")

    import app as app_module
    app_module.app.config["TESTING"] = True
    with app_module.app.test_client() as client:
        yield client
