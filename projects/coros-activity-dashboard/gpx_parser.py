"""
Parse Coros-exported GPX files into a list of track point dicts.

Each point:
  lat      float  decimal degrees
  lon      float  decimal degrees
  ele      float  metres (None if missing)
  time     str    ISO-8601 UTC (None if missing)
  hr       int    bpm (None if missing)
  cad      int    rpm/spm (None if missing)
  dist_m   float  cumulative distance from start in metres
"""

import math
import xml.etree.ElementTree as ET

# Coros uses standard GPX 1.1 + Garmin TrackPoint Extension v1 for HR/cadence
_NS = {
    "gpx": "http://www.topografix.com/GPX/1/1",
    "gpxtpx": "http://www.garmin.com/xmlschemas/TrackPointExtension/v1",
    "ns3": "http://www.garmin.com/xmlschemas/TrackPointExtension/v1",
}


def parse_gpx(gpx_text: str) -> list[dict]:
    """Return list of track point dicts, or empty list if no track found."""
    try:
        root = ET.fromstring(gpx_text)
    except ET.ParseError:
        return []

    # Detect actual namespace from the root tag so we aren't hardcoded
    ns_map = _build_ns_map(root)

    points: list[dict] = []
    for trkpt in root.iter(f"{ns_map['gpx']}trkpt"):
        lat = float(trkpt.get("lat", 0))
        lon = float(trkpt.get("lon", 0))

        ele_el = trkpt.find(f"{ns_map['gpx']}ele")
        ele = float(ele_el.text) if ele_el is not None and ele_el.text else None

        time_el = trkpt.find(f"{ns_map['gpx']}time")
        time_str = time_el.text.strip() if time_el is not None and time_el.text else None

        hr, cad = _parse_extensions(trkpt, ns_map)

        points.append(
            {"lat": lat, "lon": lon, "ele": ele, "time": time_str, "hr": hr, "cad": cad}
        )

    _add_cumulative_distance(points)
    return points


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _build_ns_map(root: ET.Element) -> dict:
    """Extract actual namespace URIs from the root element."""
    tag = root.tag  # e.g. '{http://www.topografix.com/GPX/1/1}gpx'
    if tag.startswith("{"):
        gpx_ns = tag[1 : tag.index("}")]
    else:
        gpx_ns = ""
    return {
        "gpx": f"{{{gpx_ns}}}" if gpx_ns else "",
        "gpxtpx": "{http://www.garmin.com/xmlschemas/TrackPointExtension/v1}",
    }


def _parse_extensions(trkpt: ET.Element, ns_map: dict) -> tuple[int | None, int | None]:
    hr = cad = None
    # Look for extensions child regardless of namespace
    for ext_child in trkpt:
        local = _local_name(ext_child.tag)
        if local != "extensions":
            continue
        # Recurse into extension children
        for child in ext_child.iter():
            name = _local_name(child.tag)
            if name == "hr" and child.text:
                try:
                    hr = int(child.text)
                except ValueError:
                    pass
            elif name in ("cad", "cadence") and child.text:
                try:
                    cad = int(child.text)
                except ValueError:
                    pass
    return hr, cad


def _local_name(tag: str) -> str:
    return tag[tag.index("}") + 1 :] if "}" in tag else tag


def _haversine(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in metres."""
    R = 6_371_000
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2) ** 2
    return 2 * R * math.asin(math.sqrt(min(a, 1.0)))


def _add_cumulative_distance(points: list[dict]):
    dist = 0.0
    for i, p in enumerate(points):
        if i == 0:
            p["dist_m"] = 0.0
        else:
            prev = points[i - 1]
            dist += _haversine(prev["lat"], prev["lon"], p["lat"], p["lon"])
            p["dist_m"] = round(dist, 2)
