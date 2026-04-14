"""
Track computation utilities — all in imperial units.

  pace   → min/mile  (running, hiking, walking)
  speed  → mph       (cycling)

These functions are pure (no I/O) so they can be unit-tested in isolation
and are also mirrored in the frontend JS.
"""

from __future__ import annotations

METRES_PER_MILE = 1609.344
SECONDS_PER_MINUTE = 60.0


# ---------------------------------------------------------------------------
# Pace and speed
# ---------------------------------------------------------------------------

def compute_pace(points: list[dict]) -> list[float | None]:
    """
    Return pace in min/mile for each point.

    Uses a centred difference between the previous and next point to reduce
    GPS noise. First and last points return None.
    """
    n = len(points)
    paces: list[float | None] = [None] * n

    for i in range(1, n):
        prev = points[i - 1]
        cur = points[i]
        dd = cur["dist_m"] - prev["dist_m"]  # metres
        if not (prev.get("time") and cur.get("time")) or dd <= 0:
            continue
        dt = _seconds_between(prev["time"], cur["time"])
        if dt <= 0:
            continue
        # seconds per metre → min/mile
        paces[i] = (dt / dd) * METRES_PER_MILE / SECONDS_PER_MINUTE

    return paces


def compute_speed(points: list[dict]) -> list[float | None]:
    """
    Return speed in mph for each point.

    First point returns None.
    """
    n = len(points)
    speeds: list[float | None] = [None] * n

    for i in range(1, n):
        prev = points[i - 1]
        cur = points[i]
        dd = cur["dist_m"] - prev["dist_m"]  # metres
        if not (prev.get("time") and cur.get("time")) or dd <= 0:
            continue
        dt = _seconds_between(prev["time"], cur["time"])
        if dt <= 0:
            continue
        # metres/second → mph
        speeds[i] = (dd / dt) * 3600 / METRES_PER_MILE

    return speeds


# ---------------------------------------------------------------------------
# Smoothing
# ---------------------------------------------------------------------------

def smooth_array(arr: list[float | None], window: int = 21) -> list[float | None]:
    """
    Rolling mean over a window of `window` points (total, centred).

    window=1 → identity (only the element itself).
    window=21 → ±10 neighbours on each side.
    None values are excluded from the average but preserved at positions
    that have no valid neighbours at all.
    """
    half = (window - 1) // 2
    n = len(arr)
    result: list[float | None] = []
    for i in range(n):
        lo = max(0, i - half)
        hi = min(n, i + half + 1)
        vals = [v for v in arr[lo:hi] if v is not None]
        result.append(sum(vals) / len(vals) if vals else None)
    return result


# ---------------------------------------------------------------------------
# Resampling to a fixed distance grid
# ---------------------------------------------------------------------------

def resample_to_grid(points: list[dict], step_m: float = 100.0) -> list[dict]:
    """
    Linearly interpolate all metrics onto a regular distance grid.

    Returns a new list of point dicts with keys:
      dist_m, lat, lon, ele, hr, pace_min_mile, speed_mph
    where pace/speed are smoothed.
    """
    if len(points) < 2:
        return []

    paces = smooth_array(compute_pace(points), window=21)
    speeds = smooth_array(compute_speed(points), window=21)

    # Augment original points with computed metrics
    augmented = [
        {**p, "_pace": paces[i], "_speed": speeds[i]}
        for i, p in enumerate(points)
    ]

    total = points[-1]["dist_m"]
    grid: list[dict] = []
    j = 0  # pointer into augmented

    d = 0.0
    while d <= total + 1e-6:
        # Advance j so augmented[j] is the last point with dist_m <= d
        while j < len(augmented) - 2 and augmented[j + 1]["dist_m"] <= d:
            j += 1

        p0 = augmented[j]
        p1 = augmented[j + 1] if j + 1 < len(augmented) else p0

        span = p1["dist_m"] - p0["dist_m"]
        t = (d - p0["dist_m"]) / span if span > 1e-9 else 0.0
        t = max(0.0, min(1.0, t))

        def lerp(a, b):
            if a is None or b is None:
                return a if b is None else b
            return a + (b - a) * t

        grid.append({
            "dist_m": round(d, 2),
            "lat": lerp(p0["lat"], p1["lat"]),
            "lon": lerp(p0["lon"], p1["lon"]),
            "ele": lerp(p0.get("ele"), p1.get("ele")),
            "hr": lerp(p0.get("hr"), p1.get("hr")),
            "pace_min_mile": lerp(p0["_pace"], p1["_pace"]),
            "speed_mph": lerp(p0["_speed"], p1["_speed"]),
        })
        d += step_m

    return grid


# ---------------------------------------------------------------------------
# Segment statistics
# ---------------------------------------------------------------------------

def segment_stats(
    points: list[dict],
    dist_a: float,
    dist_b: float,
) -> dict | None:
    """
    Compute summary stats for the portion of the track between dist_a and dist_b.

    Returns None if the segment contains no points (e.g. dist_a == dist_b).

    Returned dict keys:
      dist_a, dist_b, dist_miles
      elapsed_s, elapsed_min
      avg_pace_min_mile, avg_speed_mph
      avg_hr, max_hr
      ascent_ft, descent_ft
    """
    if dist_a >= dist_b:
        return None

    seg = [p for p in points if dist_a <= p["dist_m"] <= dist_b]
    if not seg:
        return None

    # Elapsed time
    elapsed_s: float | None = None
    if seg[0].get("time") and seg[-1].get("time"):
        elapsed_s = _seconds_between(seg[0]["time"], seg[-1]["time"])

    dist_m = seg[-1]["dist_m"] - seg[0]["dist_m"]
    dist_miles = dist_m / METRES_PER_MILE

    # Pace / speed from overall segment time + distance (more stable than per-point avg)
    avg_pace: float | None = None
    avg_speed: float | None = None
    if elapsed_s and dist_m > 0:
        avg_pace = (elapsed_s / dist_m) * METRES_PER_MILE / SECONDS_PER_MINUTE
        avg_speed = (dist_m / elapsed_s) * 3600 / METRES_PER_MILE

    # HR
    hr_vals = [p["hr"] for p in seg if p.get("hr") is not None]
    avg_hr = sum(hr_vals) / len(hr_vals) if hr_vals else None
    max_hr = max(hr_vals) if hr_vals else None

    # Elevation (in feet)
    ascent_ft = 0.0
    descent_ft = 0.0
    for i in range(1, len(seg)):
        e0 = seg[i - 1].get("ele")
        e1 = seg[i].get("ele")
        if e0 is not None and e1 is not None:
            diff_ft = (e1 - e0) * 3.28084
            if diff_ft > 0:
                ascent_ft += diff_ft
            else:
                descent_ft += abs(diff_ft)

    return {
        "dist_a": dist_a,
        "dist_b": dist_b,
        "dist_miles": round(dist_miles, 3),
        "elapsed_s": round(elapsed_s, 1) if elapsed_s else None,
        "elapsed_min": round(elapsed_s / 60, 2) if elapsed_s else None,
        "avg_pace_min_mile": round(avg_pace, 2) if avg_pace else None,
        "avg_speed_mph": round(avg_speed, 2) if avg_speed else None,
        "avg_hr": round(avg_hr, 1) if avg_hr else None,
        "max_hr": max_hr,
        "ascent_ft": round(ascent_ft, 1),
        "descent_ft": round(descent_ft, 1),
    }


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _seconds_between(iso_a: str, iso_b: str) -> float:
    from datetime import datetime, timezone
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    ta = datetime.strptime(iso_a, fmt).replace(tzinfo=timezone.utc)
    tb = datetime.strptime(iso_b, fmt).replace(tzinfo=timezone.utc)
    return (tb - ta).total_seconds()
