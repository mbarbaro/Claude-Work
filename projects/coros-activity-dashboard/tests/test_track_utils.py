"""
Tests for track_utils.py

Covers pace/speed computation, smoothing, resampling, and segment stats.
All in imperial units: pace in min/mile, speed in mph.
"""

import pytest
from track_utils import (
    compute_pace,
    compute_speed,
    smooth_array,
    resample_to_grid,
    segment_stats,
)
from tests.conftest import SAMPLE_POINTS


# ---------------------------------------------------------------------------
# Helper: build a points list with known timing for predictable pace/speed
# ---------------------------------------------------------------------------

def make_points(distances_m, elapsed_seconds):
    """
    distances_m: list of cumulative distances in metres
    elapsed_seconds: list of cumulative elapsed seconds from start
    Returns points with time as ISO strings and hr cycling 140→160.
    """
    from datetime import datetime, timedelta
    base = datetime(2024, 1, 15, 8, 0, 0)
    pts = []
    for i, (d, s) in enumerate(zip(distances_m, elapsed_seconds)):
        pts.append({
            "lat": 51.5 + i * 0.001,
            "lon": -0.1,
            "ele": 10.0 + i,
            "time": (base + timedelta(seconds=s)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "hr": 140 + i,
            "cad": 85,
            "dist_m": float(d),
        })
    return pts


# 1 mile = 1609.34 m, walked in 15 minutes → 4 mph, 15:00 min/mile
ONE_MILE_15MIN = make_points(
    [0, 804.67, 1609.34],
    [0, 450, 900],  # 7.5 min half, 15 min full
)


# ---------------------------------------------------------------------------
# 1. compute_pace: first point returns None (no prior point to diff against)
# ---------------------------------------------------------------------------

def test_pace_first_point_is_none():
    paces = compute_pace(ONE_MILE_15MIN)
    assert paces[0] is None


# ---------------------------------------------------------------------------
# 2. compute_pace: known 15-min/mile pace
# ---------------------------------------------------------------------------

def test_pace_correct_value():
    paces = compute_pace(ONE_MILE_15MIN)
    # Last segment: 804.67 m in 450 s → 450/804.67 * 1609.34 / 60 ≈ 15.0 min/mile
    non_null = [p for p in paces if p is not None]
    assert len(non_null) > 0
    assert all(abs(p - 15.0) < 0.5 for p in non_null), f"Unexpected paces: {non_null}"


# ---------------------------------------------------------------------------
# 3. compute_speed: known 4 mph
# ---------------------------------------------------------------------------

def test_speed_correct_value():
    speeds = compute_speed(ONE_MILE_15MIN)
    non_null = [s for s in speeds if s is not None]
    assert len(non_null) > 0
    assert all(abs(s - 4.0) < 0.2 for s in non_null), f"Unexpected speeds: {non_null}"


# ---------------------------------------------------------------------------
# 4. smooth_array: window of 1 is identity (on non-None values)
# ---------------------------------------------------------------------------

def test_smooth_window_1_is_identity():
    arr = [1.0, 2.0, 3.0, 4.0, 5.0]
    result = smooth_array(arr, window=1)
    assert result == pytest.approx(arr)


# ---------------------------------------------------------------------------
# 5. smooth_array: None values are skipped, not propagated
# ---------------------------------------------------------------------------

def test_smooth_skips_none():
    arr = [None, 2.0, 4.0, None, 6.0]
    result = smooth_array(arr, window=2)
    # Positions with only None neighbours should stay None
    # Positions with real neighbours should be averaged
    assert result[0] is None or isinstance(result[0], float)
    assert result[2] == pytest.approx(4.0, abs=1.0)  # surrounded by real values


# ---------------------------------------------------------------------------
# 6. resample_to_grid: output length matches expected step count
# ---------------------------------------------------------------------------

def test_resample_output_length():
    # 3 points spanning ~110 m, step = 50 m → expect 3 output points (0, 50, 100)
    pts = resample_to_grid(SAMPLE_POINTS, step_m=50)
    total = SAMPLE_POINTS[-1]["dist_m"]
    expected_len = int(total // 50) + 1
    assert len(pts) == expected_len


# ---------------------------------------------------------------------------
# 7. segment_stats: average HR correct over known range
# ---------------------------------------------------------------------------

def test_segment_stats_avg_hr():
    # SAMPLE_POINTS: hr = 140, 145, 150 over 0–111 m
    # Full segment → avg should be ~145
    stats = segment_stats(SAMPLE_POINTS, dist_a=0, dist_b=200)
    assert stats["avg_hr"] == pytest.approx(145.0, abs=1.0)


# ---------------------------------------------------------------------------
# 8. segment_stats: empty/zero-length range returns None, not exception
# ---------------------------------------------------------------------------

def test_segment_stats_empty_range():
    # dist_a == dist_b → no points in range
    stats = segment_stats(SAMPLE_POINTS, dist_a=50, dist_b=50)
    assert stats is None or stats.get("avg_hr") is None
