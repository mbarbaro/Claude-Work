"""
Tests for gpx_parser.py

All functions are pure (no I/O), so no mocks needed.
"""

import pytest
from gpx_parser import parse_gpx
from tests.conftest import SAMPLE_GPX


# ---------------------------------------------------------------------------
# 1. Minimal trkpt → lat/lon parsed correctly
# ---------------------------------------------------------------------------

MINIMAL_GPX = """\
<?xml version="1.0" encoding="UTF-8"?>
<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1">
  <trk><trkseg>
    <trkpt lat="48.858844" lon="2.294351"></trkpt>
    <trkpt lat="48.859000" lon="2.294500"></trkpt>
  </trkseg></trk>
</gpx>
"""


def test_parses_lat_lon():
    pts = parse_gpx(MINIMAL_GPX)
    assert len(pts) == 2
    assert pts[0]["lat"] == pytest.approx(48.858844)
    assert pts[0]["lon"] == pytest.approx(2.294351)


# ---------------------------------------------------------------------------
# 2. Elevation field populated
# ---------------------------------------------------------------------------

def test_parses_elevation():
    pts = parse_gpx(SAMPLE_GPX)
    assert pts[0]["ele"] == pytest.approx(10.0)
    assert pts[1]["ele"] == pytest.approx(12.0)
    assert pts[2]["ele"] == pytest.approx(15.0)


# ---------------------------------------------------------------------------
# 3. Time preserved as ISO string
# ---------------------------------------------------------------------------

def test_parses_time():
    pts = parse_gpx(SAMPLE_GPX)
    assert pts[0]["time"] == "2024-01-15T08:00:00Z"
    assert pts[2]["time"] == "2024-01-15T08:02:00Z"


# ---------------------------------------------------------------------------
# 4. HR from Garmin extensions
# ---------------------------------------------------------------------------

def test_parses_hr():
    pts = parse_gpx(SAMPLE_GPX)
    assert pts[0]["hr"] == 140
    assert pts[1]["hr"] == 145
    assert pts[2]["hr"] == 150


# ---------------------------------------------------------------------------
# 5. Cadence from Garmin extensions
# ---------------------------------------------------------------------------

def test_parses_cadence():
    pts = parse_gpx(SAMPLE_GPX)
    assert pts[0]["cad"] == 85
    assert pts[2]["cad"] == 88


# ---------------------------------------------------------------------------
# 6. First point always has dist_m = 0
# ---------------------------------------------------------------------------

def test_first_point_dist_zero():
    pts = parse_gpx(SAMPLE_GPX)
    assert pts[0]["dist_m"] == 0.0


# ---------------------------------------------------------------------------
# 7. dist_m is monotonically non-decreasing
# ---------------------------------------------------------------------------

def test_dist_monotonically_increasing():
    pts = parse_gpx(SAMPLE_GPX)
    for i in range(1, len(pts)):
        assert pts[i]["dist_m"] >= pts[i - 1]["dist_m"], (
            f"dist_m decreased at index {i}: {pts[i-1]['dist_m']} → {pts[i]['dist_m']}"
        )


# ---------------------------------------------------------------------------
# 8. Invalid XML → empty list, no exception
# ---------------------------------------------------------------------------

def test_invalid_xml_returns_empty():
    result = parse_gpx("this is not xml <<>>")
    assert result == []


# ---------------------------------------------------------------------------
# 9. Valid XML but no trkpt elements → empty list
# ---------------------------------------------------------------------------

NO_TRACK_GPX = """\
<?xml version="1.0" encoding="UTF-8"?>
<gpx xmlns="http://www.topografix.com/GPX/1/1" version="1.1">
  <metadata><name>Empty</name></metadata>
</gpx>
"""


def test_no_trkpt_returns_empty():
    result = parse_gpx(NO_TRACK_GPX)
    assert result == []


# ---------------------------------------------------------------------------
# Bonus: missing optional fields → None, not error
# ---------------------------------------------------------------------------

def test_missing_optional_fields_are_none():
    pts = parse_gpx(MINIMAL_GPX)
    assert pts[0]["ele"] is None
    assert pts[0]["time"] is None
    assert pts[0]["hr"] is None
    assert pts[0]["cad"] is None
