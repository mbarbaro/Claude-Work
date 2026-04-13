"""
Flask backend for the Coros Activity Dashboard.

Environment variables required:
  COROS_EMAIL     — your Coros account email
  COROS_PASSWORD  — your Coros account password
  COROS_REGION    — 'us' (default), 'eu', or 'cn'

Run:
  python app.py
  open http://localhost:5000
"""

import os
import sys
import threading
from pathlib import Path

from flask import Flask, Response, jsonify, request, send_from_directory
from flask_cors import CORS

import db
from coros_client import CorosClient, CorosAPIError, GPS_SPORT_TYPES
from gpx_parser import parse_gpx

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

BASE_DIR = Path(__file__).parent
FRONTEND_DIR = BASE_DIR / "frontend"

app = Flask(__name__, static_folder=None)
CORS(app)

# ---------------------------------------------------------------------------
# Sync state (single background thread at a time)
# ---------------------------------------------------------------------------

_sync_lock = threading.Lock()
_sync_state: dict = {"running": False, "progress": "", "error": None, "done": 0, "total": 0}


def _make_client() -> CorosClient:
    email = os.environ.get("COROS_EMAIL", "").strip()
    password = os.environ.get("COROS_PASSWORD", "").strip()
    region = os.environ.get("COROS_REGION", "us").strip()
    if not email or not password:
        raise RuntimeError("Set COROS_EMAIL and COROS_PASSWORD environment variables.")
    return CorosClient(email, password, region)


def _sync_worker(start_day: str | None, end_day: str | None, sport_filter: list[int] | None):
    global _sync_state
    try:
        client = _make_client()

        _sync_state["progress"] = "Fetching activity list from Coros…"
        activities = client.list_activities(start_day, end_day, sport_filter)

        _sync_state["total"] = len(activities)
        _sync_state["done"] = 0

        for i, act in enumerate(activities):
            aid = act["labelId"]
            sport_type = act.get("sportType", 0)
            name = act.get("name") or aid
            _sync_state["progress"] = f"({i + 1}/{len(activities)}) {name}"

            # Always upsert metadata
            if not db.activity_exists(aid):
                db.upsert_activity(act)

            # Download GPS track for outdoor activities that don't have one yet
            if sport_type in GPS_SPORT_TYPES and not db.has_track(aid):
                try:
                    gpx_text = client.download_gpx(aid, sport_type)
                    points = parse_gpx(gpx_text)
                    if points:
                        db.update_track(aid, points)
                except CorosAPIError as exc:
                    _sync_state["progress"] = f"Track skipped for {name}: {exc}"
                except Exception as exc:
                    _sync_state["progress"] = f"Track error for {name}: {exc}"

            _sync_state["done"] = i + 1

        _sync_state["progress"] = f"Sync complete — {len(activities)} activities processed."
        _sync_state["error"] = None

    except Exception as exc:
        _sync_state["error"] = str(exc)
        _sync_state["progress"] = f"Sync failed: {exc}"
    finally:
        _sync_state["running"] = False


# ---------------------------------------------------------------------------
# API routes
# ---------------------------------------------------------------------------

@app.post("/api/sync")
def api_sync():
    with _sync_lock:
        if _sync_state["running"]:
            return jsonify({"error": "A sync is already running"}), 409
        _sync_state.update({"running": True, "progress": "Starting…", "error": None, "done": 0, "total": 0})

    body = request.get_json(silent=True) or {}
    start_day = body.get("start_day")  # 'YYYYMMDD'
    end_day = body.get("end_day")
    sport_filter = body.get("sport_types")  # list[int] or None

    t = threading.Thread(
        target=_sync_worker, args=(start_day, end_day, sport_filter), daemon=True
    )
    t.start()
    return jsonify({"status": "started"})


@app.get("/api/sync/status")
def api_sync_status():
    return jsonify(_sync_state)


@app.get("/api/routes")
def api_routes():
    return jsonify(db.get_routes())


@app.get("/api/routes/<path:route_hash>/efforts")
def api_route_efforts(route_hash: str):
    return jsonify(db.get_route_efforts(route_hash))


@app.get("/api/activities")
def api_activities():
    return jsonify(db.get_all_activities())


@app.get("/api/activities/<activity_id>/track")
def api_activity_track(activity_id: str):
    track = db.get_activity_track(activity_id)
    if track is None:
        return jsonify({"error": "Track not found — try fetching it first"}), 404
    return jsonify(track)


@app.post("/api/activities/<activity_id>/fetch-track")
def api_fetch_track(activity_id: str):
    """On-demand GPS track download for a single activity."""
    meta = db.get_activity_meta(activity_id)
    if not meta:
        return jsonify({"error": "Activity not found"}), 404
    if meta["has_track"]:
        return jsonify({"status": "already_fetched"})
    try:
        client = _make_client()
        gpx_text = client.download_gpx(activity_id, meta["sport_type"])
        points = parse_gpx(gpx_text)
        if not points:
            return jsonify({"error": "GPX file contained no track points"}), 422
        db.update_track(activity_id, points)
        return jsonify({"status": "ok", "points": len(points)})
    except (CorosAPIError, RuntimeError) as exc:
        return jsonify({"error": str(exc)}), 500


# ---------------------------------------------------------------------------
# Serve frontend
# ---------------------------------------------------------------------------

@app.get("/")
def index():
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.get("/<path:filename>")
def static_files(filename: str):
    return send_from_directory(FRONTEND_DIR, filename)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    db.init_db()
    missing = [v for v in ("COROS_EMAIL", "COROS_PASSWORD") if not os.environ.get(v)]
    if missing:
        print(f"ERROR: Missing environment variables: {', '.join(missing)}", file=sys.stderr)
        print("Copy .env.example to .env, fill in your credentials, then run: source .env && python app.py", file=sys.stderr)
        sys.exit(1)

    print("Coros Activity Dashboard running at http://localhost:5000")
    app.run(debug=False, port=5000)
