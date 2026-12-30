# SPDX-License-Identifier: MIT
"""Western Tropical astrology core math (pure Python + Skyfield DE421)."""
from __future__ import annotations

import datetime as _dt
from typing import Any, Dict, List, Optional

from .ephemeris import (
    DISCLAIMER,
    compute_angles,
    compute_house_cusps,
    compute_planets,
    house_of_longitude,
    parse_utc_datetime,
    sign_info,
)

MAJOR_ASPECTS = (
    ("Conjunction", 0.0, 8.0),
    ("Sextile", 60.0, 6.0),
    ("Square", 90.0, 7.0),
    ("Trine", 120.0, 8.0),
    ("Opposition", 180.0, 8.0),
)


def _min_sep(a: float, b: float) -> float:
    d = abs((a - b) % 360.0)
    return 360.0 - d if d > 180.0 else d


def _find_aspects(bodies_a: List[Dict[str, Any]], bodies_b: Optional[List[Dict[str, Any]]] = None) -> List[Dict[str, Any]]:
    results = []
    same = bodies_b is None
    b_list = bodies_a if same else bodies_b
    for i, pa in enumerate(bodies_a):
        j_start = i + 1 if same else 0
        for j in range(j_start, len(b_list)):
            pb = b_list[j]
            sep = _min_sep(pa["lon"], pb["lon"])
            for asp_name, angle, max_orb in MAJOR_ASPECTS:
                orb = abs(sep - angle)
                if orb <= max_orb:
                    results.append({
                        "a": pa["body"],
                        "b": pb["body"],
                        "aspect": asp_name,
                        "angle": angle,
                        "orb": round(orb, 2),
                    })
                    break
    return sorted(results, key=lambda r: r["orb"])


def sky_today() -> Dict[str, Any]:
    now = _dt.datetime.now(_dt.timezone.utc)
    return compute_planets(now, include_outer=True)


def natal_chart(
    date: str,
    time: Optional[str] = None,
    timezone: str = "UTC",
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    house_system: str = "whole_sign",
) -> Dict[str, Any]:
    """Compute Tropical natal chart with optional Placidus/Equal/Whole-Sign houses."""
    utc_dt, has_time = parse_utc_datetime(date, time, timezone)
    data = compute_planets(utc_dt, include_outer=True)

    angles = None
    cusps: List[float] = []
    used_system = house_system
    if has_time and lat is not None and lon is not None:
        raw = compute_angles(utc_dt, lat, lon)
        cusps, used_system = compute_house_cusps(
            raw["asc_tropical"], raw["mc_tropical"], raw["ramc_deg"], raw["obliquity_deg"], lat, house_system
        )
        angles = {
            "asc": sign_info(raw["asc_tropical"]),
            "mc": sign_info(raw["mc_tropical"]),
            "house_system": used_system,
            "cusps": [{"house": i + 1, **sign_info(c)} for i, c in enumerate(cusps)],
            "polar_warning": raw["polar_warning"],
        }

    rows = []
    for p in data["positions"]:
        if p["body"] in ("Rahu", "Ketu"):
            label = "North Node" if p["body"] == "Rahu" else "South Node"
        else:
            label = p["body"]
        tlon = p["tropical"]["longitude"]
        house = house_of_longitude(tlon, cusps) if cusps else None
        rows.append({
            "body": label,
            "lon": tlon,
            "sign": p["tropical"]["sign"],
            "dms": p["tropical"]["dms"],
            "house": house,
            "retrograde": p["retrograde"],
        })

    return {
        "utc": data["utc"],
        "has_explicit_time": has_time,
        "angles": angles,
        "rows": rows,
        "aspects": _find_aspects([r for r in rows if r["body"] != "South Node"]),
        "disclaimer": DISCLAIMER,
    }


def synastry_aspects(
    date1: str,
    date2: str,
    time1: Optional[str] = None,
    time2: Optional[str] = None,
    timezone1: str = "UTC",
    timezone2: str = "UTC",
) -> Dict[str, Any]:
    u1, _ = parse_utc_datetime(date1, time1, timezone1)
    u2, _ = parse_utc_datetime(date2, time2, timezone2)
    p1 = [{"body": p["body"], "lon": p["tropical"]["longitude"]} for p in compute_planets(u1, include_outer=True)["positions"] if p["body"] != "Ketu"]
    p2 = [{"body": p["body"], "lon": p["tropical"]["longitude"]} for p in compute_planets(u2, include_outer=True)["positions"] if p["body"] != "Ketu"]
    return {"utc1": u1.isoformat().replace("+00:00", "Z"), "utc2": u2.isoformat().replace("+00:00", "Z"), "aspects": _find_aspects(p1, p2), "disclaimer": DISCLAIMER}
