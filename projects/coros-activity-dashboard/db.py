"""
SQLite cache for Coros activities and GPS tracks.

Schema:
  activities — one row per activity, stores metadata + optional GPS track as JSON.

The route_hash column groups activities that follow the same route so the
dashboard can compare efforts. Hash derivation: start lat/lon (3dp) + midpoint
lat/lon (3dp) + distance bucket (500m). Three decimal places ≈ 111m precision,
good enough to group efforts on the same route while still differentiating
nearby routes.
"""

import json
import os
import sqlite3

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "data", "activities.db")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS activities (
    id              TEXT PRIMARY KEY,
    name            TEXT,
    sport_type      INTEGER,
    date            INTEGER,
    start_time      TEXT,
    total_time      INTEGER,
    total_distance  REAL,
    avg_hr          INTEGER,
    max_hr          INTEGER,
    total_ascent    REAL,
    calories        INTEGER,
    training_load   INTEGER,
    track_json      TEXT,
    route_hash      TEXT,
    has_track       INTEGER DEFAULT 0,
    synced_at       TEXT
);
CREATE INDEX IF NOT EXISTS idx_route_hash ON activities(route_hash);
CREATE INDEX IF NOT EXISTS idx_date ON activities(date);
"""


def _conn() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init_db():
    with _conn() as c:
        c.executescript(_SCHEMA)


# ------------------------------------------------------------------
# Route hash
# ------------------------------------------------------------------

def compute_route_hash(points: list[dict], total_distance: float) -> str | None:
    if not points or len(points) < 2:
        return None
    start = points[0]
    mid = points[len(points) // 2]
    # Distance bucket in 500m steps
    dist_bucket = round((total_distance or 0) / 500) * 500
    slat = round(start["lat"], 3)
    slon = round(start["lon"], 3)
    mlat = round(mid["lat"], 3)
    mlon = round(mid["lon"], 3)
    return f"{slat},{slon}|{mlat},{mlon}|{dist_bucket}"


# ------------------------------------------------------------------
# Write
# ------------------------------------------------------------------

def upsert_activity(act: dict, track_points: list[dict] | None = None) -> str | None:
    """Insert or update activity metadata. Returns route_hash if track provided."""
    route_hash = None
    track_json = None
    has_track = 0

    if track_points:
        route_hash = compute_route_hash(track_points, act.get("totalDistance") or 0)
        track_json = json.dumps(track_points)
        has_track = 1

    with _conn() as c:
        c.execute(
            """
            INSERT OR REPLACE INTO activities
              (id, name, sport_type, date, start_time, total_time, total_distance,
               avg_hr, max_hr, total_ascent, calories, training_load,
               track_json, route_hash, has_track, synced_at)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,datetime('now'))
            """,
            (
                act["labelId"],
                act.get("name"),
                act.get("sportType"),
                act.get("date"),
                act.get("startTime"),
                act.get("totalTime"),
                act.get("totalDistance"),
                act.get("avgHr"),
                act.get("maxHr"),
                act.get("totalAscent"),
                act.get("calorie"),
                act.get("trainingLoad"),
                track_json,
                route_hash,
                has_track,
            ),
        )
    return route_hash


def update_track(activity_id: str, track_points: list[dict]) -> str | None:
    """Store GPS track for an existing activity row."""
    with _conn() as c:
        row = c.execute(
            "SELECT total_distance FROM activities WHERE id=?", (activity_id,)
        ).fetchone()
        if not row:
            return None
        route_hash = compute_route_hash(track_points, row["total_distance"] or 0)
        c.execute(
            "UPDATE activities SET track_json=?, route_hash=?, has_track=1 WHERE id=?",
            (json.dumps(track_points), route_hash, activity_id),
        )
    return route_hash


# ------------------------------------------------------------------
# Read
# ------------------------------------------------------------------

def activity_exists(activity_id: str) -> bool:
    with _conn() as c:
        return bool(
            c.execute("SELECT 1 FROM activities WHERE id=?", (activity_id,)).fetchone()
        )


def has_track(activity_id: str) -> bool:
    with _conn() as c:
        row = c.execute(
            "SELECT has_track FROM activities WHERE id=?", (activity_id,)
        ).fetchone()
        return bool(row and row["has_track"])


def get_all_activities() -> list[dict]:
    with _conn() as c:
        rows = c.execute(
            """
            SELECT id, name, sport_type, date, start_time, total_time,
                   total_distance, avg_hr, max_hr, total_ascent, calories,
                   training_load, route_hash, has_track
            FROM activities
            ORDER BY date DESC, start_time DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def get_routes() -> list[dict]:
    """Return one row per route group (activities that share a route_hash)."""
    with _conn() as c:
        rows = c.execute(
            """
            SELECT
                route_hash,
                sport_type,
                COUNT(*)                        AS effort_count,
                MIN(total_time)                 AS best_time,
                MAX(total_time)                 AS worst_time,
                AVG(total_distance)             AS avg_distance,
                MAX(date)                       AS last_date,
                MIN(date)                       AS first_date,
                AVG(avg_hr)                     AS avg_hr,
                AVG(total_ascent)               AS avg_ascent
            FROM activities
            WHERE route_hash IS NOT NULL AND has_track = 1
            GROUP BY route_hash
            ORDER BY effort_count DESC, last_date DESC
            """
        ).fetchall()
    return [dict(r) for r in rows]


def get_route_efforts(route_hash: str) -> list[dict]:
    with _conn() as c:
        rows = c.execute(
            """
            SELECT id, name, sport_type, date, start_time, total_time,
                   total_distance, avg_hr, max_hr, total_ascent, calories,
                   training_load, has_track
            FROM activities
            WHERE route_hash=?
            ORDER BY date DESC
            """,
            (route_hash,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_activity_track(activity_id: str) -> list[dict] | None:
    with _conn() as c:
        row = c.execute(
            "SELECT track_json FROM activities WHERE id=?", (activity_id,)
        ).fetchone()
    if row and row["track_json"]:
        return json.loads(row["track_json"])
    return None


def get_activity_meta(activity_id: str) -> dict | None:
    with _conn() as c:
        row = c.execute(
            "SELECT * FROM activities WHERE id=?", (activity_id,)
        ).fetchone()
    return dict(row) if row else None
