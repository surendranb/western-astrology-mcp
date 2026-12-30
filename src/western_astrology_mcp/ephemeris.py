# SPDX-License-Identifier: MIT
"""Shared MIT astronomy & sidereal math engine (Skyfield + NASA JPL DE421).

Single source of truth across astrology-mcp, panchangam, vedic-astrology-mcp,
and western-astrology-mcp. Covers 1900-01-01 to 2050-01-01 (DE421 range).
Note: Mean ayanamsas (Lahiri/KP/Raman/Fagan-Bradley) are used; typical
difference vs nutated Swiss Ephemeris is +/- 1-2 arcminutes.
"""
from __future__ import annotations

import datetime as _dt
import math
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

from skyfield import almanac
from skyfield.api import Loader, wgs84
from skyfield.framelib import ecliptic_frame

SIGNS: Tuple[str, ...] = (
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
)
VEDIC_SIGNS: Tuple[str, ...] = (
    "Mesha", "Vrishabha", "Mithuna", "Karka", "Simha", "Kanya",
    "Tula", "Vrishchika", "Dhanu", "Makara", "Kumbha", "Meena",
)
SIGN_LORDS: Tuple[str, ...] = (
    "Mars", "Venus", "Mercury", "Moon", "Sun", "Mercury",
    "Venus", "Mars", "Jupiter", "Saturn", "Saturn", "Jupiter",
)
NAKSHATRAS: Tuple[str, ...] = (
    "Ashwini", "Bharani", "Krittika", "Rohini", "Mrigashira", "Ardra",
    "Punarvasu", "Pushya", "Ashlesha", "Magha", "Purva Phalguni", "Uttara Phalguni",
    "Hasta", "Chitra", "Swati", "Vishakha", "Anuradha", "Jyeshtha",
    "Mula", "Purva Ashadha", "Uttara Ashadha", "Shravana", "Dhanishta", "Shatabhisha",
    "Purva Bhadrapada", "Uttara Bhadrapada", "Revati",
)
NAKSHATRA_LORDS: Tuple[str, ...] = (
    "Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury",
) * 3

# J2000.0 (JD 2451545.0) mean ayanamsa anchors in degrees
AYANAMSA_J2000: Dict[str, float] = {
    "lahiri": 23.857092,        # 23d 51m 25.532s (Chitrapaksha / Indian Ephemeris)
    "kp": 23.758056,            # 23d 45m 29.000s (Krishnamurti Paddhati / Newcomb)
    "raman": 22.460148,         # B.V. Raman
    "fagan_bradley": 24.736389, # Western sidereal
}
PRECESSION_DEG_PER_YEAR = 50.290966 / 3600.0

DE421_BODIES: Tuple[Tuple[str, str], ...] = (
    ("Sun", "sun"),
    ("Moon", "moon"),
    ("Mercury", "mercury"),
    ("Venus", "venus"),
    ("Mars", "mars"),
    ("Jupiter", "jupiter barycenter"),
    ("Saturn", "saturn barycenter"),
    ("Uranus", "uranus barycenter"),
    ("Neptune", "neptune barycenter"),
    ("Pluto", "pluto barycenter"),
)

DISCLAIMER = "Educational / traditional calculation — not medical, financial, or legal advice."


class EphemerisInputError(ValueError):
    """[INPUT_FIXABLE] Invalid date, time, timezone, or coordinate input."""


class EphemerisUnavailableError(RuntimeError):
    """[ENVIRONMENT_FIXABLE] DE421 ephemeris kernel could not be loaded."""


def _find_ephemeris_path() -> Path:
    explicit = os.getenv("EPHEMERIS_PATH")
    if explicit:
        return Path(explicit).expanduser()
    candidates = [
        Path.home() / ".cache" / "ephemeris" / "de421.bsp",
        Path.home() / ".cache" / "astrology-ephemeris" / "de421.bsp",
    ]
    for p in candidates:
        if p.exists():
            return p
    return candidates[0]


@lru_cache(maxsize=1)
def get_ephemeris() -> Tuple[Any, Any]:
    """Load Skyfield timescale and JPL DE421 ephemeris kernel once per process."""
    path = _find_ephemeris_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        load = Loader(str(path.parent))
        eph = load(path.name)
        ts = load.timescale()
        return ts, eph
    except Exception as exc:
        raise EphemerisUnavailableError(
            f"[ENVIRONMENT_FIXABLE: STOP & ASK HUMAN] Failed to load DE421 ephemeris at {path}: {exc}. "
            "Ensure internet access on first run so Skyfield can cache de421.bsp (~17 MB), or set "
            "EPHEMERIS_PATH=/path/to/de421.bsp."
        ) from exc


def parse_utc_datetime(
    date_str: Optional[str] = None,
    time_str: Optional[str] = None,
    timezone_str: str = "UTC",
) -> Tuple[_dt.datetime, bool]:
    """Parse date/time in IANA timezone to UTC datetime.

    Returns (utc_dt, has_explicit_time). Defaults to current UTC when date_str is None.
    """
    if not date_str:
        return _dt.datetime.now(_dt.timezone.utc), True

    try:
        d = _dt.date.fromisoformat(date_str.strip())
    except Exception as exc:
        raise EphemerisInputError(
            f"[INPUT_FIXABLE] Invalid date '{date_str}'. Use ISO format YYYY-MM-DD (e.g. '1995-05-14')."
        ) from exc

    if d.year < 1900 or d.year > 2049:
        raise EphemerisInputError(
            f"[INPUT_FIXABLE] Date {d.isoformat()} is outside JPL DE421 range (1900-01-01 to 2049-12-31)."
        )

    try:
        tz = ZoneInfo(timezone_str.strip() if timezone_str else "UTC")
    except Exception as exc:
        raise EphemerisInputError(
            f"[INPUT_FIXABLE] Unknown IANA timezone '{timezone_str}'. Examples: 'UTC', 'Asia/Kolkata', "
            "'America/New_York', 'Europe/London'."
        ) from exc

    if time_str and time_str.strip():
        raw = time_str.strip()
        parts = raw.split(":")
        try:
            hh = int(parts[0])
            mm = int(parts[1]) if len(parts) > 1 else 0
            ss = int(parts[2]) if len(parts) > 2 else 0
            tm = _dt.time(hh, mm, ss)
        except Exception as exc:
            raise EphemerisInputError(
                f"[INPUT_FIXABLE] Invalid time '{time_str}'. Use 24-hour HH:MM or HH:MM:SS (e.g. '09:30' or '21:15')."
            ) from exc
        local_dt = _dt.datetime.combine(d, tm, tzinfo=tz)
        return local_dt.astimezone(_dt.timezone.utc), True

    local_dt = _dt.datetime.combine(d, _dt.time(12, 0, 0), tzinfo=tz)
    return local_dt.astimezone(_dt.timezone.utc), False


def utc_to_skyfield_time(ts: Any, dt_utc: _dt.datetime) -> Any:
    if dt_utc.tzinfo is None:
        dt_utc = dt_utc.replace(tzinfo=_dt.timezone.utc)
    else:
        dt_utc = dt_utc.astimezone(_dt.timezone.utc)
    sec = dt_utc.second + dt_utc.microsecond / 1_000_000.0
    return ts.utc(dt_utc.year, dt_utc.month, dt_utc.day, dt_utc.hour, dt_utc.minute, sec)


def ayanamsa_degrees(jd_ut: float, system: str = "lahiri") -> float:
    """Mean ayanamsa in degrees for a given Julian Date (UT)."""
    key = (system or "lahiri").strip().lower()
    if key not in AYANAMSA_J2000:
        valid = ", ".join(sorted(AYANAMSA_J2000))
        raise EphemerisInputError(
            f"[INPUT_FIXABLE] Unknown ayanamsa '{system}'. Choose one of: {valid}."
        )
    years_since_j2000 = (jd_ut - 2451545.0) / 365.25
    return AYANAMSA_J2000[key] + years_since_j2000 * PRECESSION_DEG_PER_YEAR


def obliquity_degrees(jd_ut: float) -> float:
    """Mean obliquity of the ecliptic (Meeus) in degrees."""
    t_cent = (jd_ut - 2451545.0) / 36525.0
    return 23.4392911 - 0.0130042 * t_cent


def mean_rahu_longitude(jd_ut: float) -> float:
    """Mean ascending lunar node (Rahu) tropical longitude in degrees [0, 360)."""
    t_cent = (jd_ut - 2451545.0) / 36525.0
    omega = (
        125.04452
        - 1934.136261 * t_cent
        + 0.0020708 * (t_cent ** 2)
        + (t_cent ** 3) / 450000.0
    )
    return omega % 360.0


def fmt_dms(deg: float) -> str:
    d_mod = deg % 30.0
    whole = int(d_mod)
    rem_min = (d_mod - whole) * 60.0
    mins = int(rem_min)
    secs = int(round((rem_min - mins) * 60.0))
    if secs == 60:
        secs = 0
        mins += 1
    if mins == 60:
        mins = 0
        whole += 1
    return f"{whole:02d}°{mins:02d}'{secs:02d}\""


def fmt_deg_full(deg: float) -> str:
    d = deg % 360.0
    whole = int(d)
    mins = int(round((d - whole) * 60.0))
    if mins == 60:
        mins = 0
        whole += 1
    return f"{whole}°{mins:02d}'"


def sign_info(lon_deg: float) -> Dict[str, Any]:
    lon = lon_deg % 360.0
    idx = int(lon // 30.0) % 12
    deg_in_sign = lon % 30.0
    return {
        "longitude": round(lon, 4),
        "sign_index": idx,
        "sign": SIGNS[idx],
        "vedic_sign": VEDIC_SIGNS[idx],
        "sign_lord": SIGN_LORDS[idx],
        "deg_in_sign": round(deg_in_sign, 4),
        "dms": fmt_dms(deg_in_sign),
    }


def nakshatra_info(sidereal_lon: float) -> Dict[str, Any]:
    lon = sidereal_lon % 360.0
    span = 360.0 / 27.0
    pada_span = span / 4.0
    idx = int(lon // span) % 27
    pada = int((lon % span) // pada_span) + 1
    return {
        "index": idx + 1,
        "name": NAKSHATRAS[idx],
        "lord": NAKSHATRA_LORDS[idx],
        "pada": min(4, max(1, pada)),
        "progress": (lon % span) / span,
    }


def _angular_delta(a: float, b: float) -> float:
    return ((b - a + 540.0) % 360.0) - 180.0


def body_tropical_longitude(ts: Any, eph: Any, dt_utc: _dt.datetime, body_key: str) -> float:
    t = utc_to_skyfield_time(ts, dt_utc)
    earth = eph["earth"]
    target = eph[body_key]
    _, lon, _ = earth.at(t).observe(target).apparent().frame_latlon(ecliptic_frame)
    return float(lon.degrees) % 360.0


def compute_planets(
    dt_utc: _dt.datetime,
    include_outer: bool = True,
    ayanamsa_system: str = "lahiri",
) -> Dict[str, Any]:
    """Compute tropical and sidereal positions, retrograde flags, and nakshatras."""
    ts, eph = get_ephemeris()
    t = utc_to_skyfield_time(ts, dt_utc)
    jd_ut = float(t.ut1)
    ayan = ayanamsa_degrees(jd_ut, ayanamsa_system)

    dt_prev = dt_utc - _dt.timedelta(hours=6)
    dt_next = dt_utc + _dt.timedelta(hours=6)
    t_prev = utc_to_skyfield_time(ts, dt_prev)
    t_next = utc_to_skyfield_time(ts, dt_next)
    earth = eph["earth"]

    bodies = DE421_BODIES if include_outer else DE421_BODIES[:7]
    positions: List[Dict[str, Any]] = []

    for label, key in bodies:
        target = eph[key]
        _, lon_now, _ = earth.at(t).observe(target).apparent().frame_latlon(ecliptic_frame)
        _, lon_p, _ = earth.at(t_prev).observe(target).apparent().frame_latlon(ecliptic_frame)
        _, lon_n, _ = earth.at(t_next).observe(target).apparent().frame_latlon(ecliptic_frame)
        trop = float(lon_now.degrees) % 360.0
        speed_day = _angular_delta(float(lon_p.degrees), float(lon_n.degrees)) * 2.0
        sid = (trop - ayan) % 360.0
        positions.append({
            "body": label,
            "tropical": sign_info(trop),
            "sidereal": sign_info(sid),
            "nakshatra": nakshatra_info(sid),
            "speed_deg_per_day": round(speed_day, 4),
            "retrograde": speed_day < 0.0 and label not in ("Sun", "Moon"),
        })

    rahu_trop = mean_rahu_longitude(jd_ut)
    ketu_trop = (rahu_trop + 180.0) % 360.0
    for label, trop in (("Rahu", rahu_trop), ("Ketu", ketu_trop)):
        sid = (trop - ayan) % 360.0
        positions.append({
            "body": label,
            "tropical": sign_info(trop),
            "sidereal": sign_info(sid),
            "nakshatra": nakshatra_info(sid),
            "speed_deg_per_day": -0.053,
            "retrograde": True,
        })

    return {
        "utc": dt_utc.isoformat().replace("+00:00", "Z"),
        "jd_ut": round(jd_ut, 6),
        "gast_hours": round(float(t.gast), 6),
        "ayanamsa_system": ayanamsa_system,
        "ayanamsa_degrees": round(ayan, 4),
        "ayanamsa_dms": fmt_deg_full(ayan),
        "positions": positions,
    }


def compute_angles(dt_utc: _dt.datetime, lat: float, lon: float) -> Dict[str, Any]:
    """Compute Tropical Ascendant (Lagna) and Midheaven (MC)."""
    if not (-90.0 <= lat <= 90.0) or not (-180.0 <= lon <= 180.0):
        raise EphemerisInputError(
            f"[INPUT_FIXABLE] Invalid coordinates lat={lat}, lon={lon}. Latitude must be [-90, 90], longitude [-180, 180]."
        )
    ts, _ = get_ephemeris()
    t = utc_to_skyfield_time(ts, dt_utc)
    jd_ut = float(t.ut1)
    eps = math.radians(obliquity_degrees(jd_ut))
    ramc = math.radians((float(t.gast) * 15.0 + lon) % 360.0)
    phi = math.radians(lat)

    mc_rad = math.atan2(math.sin(ramc), math.cos(ramc) * math.cos(eps))
    mc = math.degrees(mc_rad) % 360.0

    asc_rad = math.atan2(
        math.cos(ramc),
        -(math.sin(ramc) * math.cos(eps) + math.tan(phi) * math.sin(eps)),
    )
    asc = math.degrees(asc_rad) % 360.0

    polar_warning = abs(lat) >= 66.5
    return {
        "asc_tropical": asc,
        "mc_tropical": mc,
        "ramc_deg": round(math.degrees(ramc) % 360.0, 4),
        "obliquity_deg": round(math.degrees(eps), 4),
        "polar_warning": polar_warning,
    }


def _placidus_cusp(ramc_deg: float, eps_deg: float, lat_deg: float, house_offset_deg: float, factor: float) -> float:
    """Iterative Placidus cusp solver for quadrants 11/12/2/3."""
    eps = math.radians(eps_deg)
    phi = math.radians(lat_deg)
    ramc = ramc_deg % 360.0
    ra = (ramc + house_offset_deg) % 360.0
    for _ in range(30):
        sin_dec = math.sin(eps) * math.sin(math.radians(ra))
        sin_dec = max(-0.999999, min(0.999999, sin_dec))
        dec = math.asin(sin_dec)
        x = -math.tan(phi) * math.tan(dec)
        if abs(x) >= 1.0:
            raise ValueError("Polar semi-arc undefined")
        dsa = math.degrees(math.acos(x))
        if factor > 0:
            new_ra = (ramc + factor * dsa) % 360.0
        else:
            new_ra = (ramc + 180.0 + factor * (180.0 - dsa)) % 360.0
        if abs(_angular_delta(ra, new_ra)) < 1e-4:
            ra = new_ra
            break
        ra = new_ra
    ra_rad = math.radians(ra)
    lon = math.degrees(math.atan2(math.sin(ra_rad), math.cos(ra_rad) * math.cos(eps))) % 360.0
    return lon


def compute_house_cusps(
    asc_deg: float,
    mc_deg: float,
    ramc_deg: float,
    eps_deg: float,
    lat_deg: float,
    system: str = "whole_sign",
) -> Tuple[List[float], str]:
    """Return 12 house cusps [H1..H12] and the actual system used."""
    sys_key = (system or "whole_sign").strip().lower()
    if sys_key == "whole_sign":
        start = math.floor((asc_deg % 360.0) / 30.0) * 30.0
        return [(start + 30.0 * i) % 360.0 for i in range(12)], "whole_sign"
    if sys_key == "equal":
        return [(asc_deg + 30.0 * i) % 360.0 for i in range(12)], "equal"
    if sys_key == "placidus":
        if abs(lat_deg) >= 66.5:
            start = math.floor((asc_deg % 360.0) / 30.0) * 30.0
            return [(start + 30.0 * i) % 360.0 for i in range(12)], "whole_sign (polar fallback)"
        try:
            h11 = _placidus_cusp(ramc_deg, eps_deg, lat_deg, 30.0, 1.0 / 3.0)
            h12 = _placidus_cusp(ramc_deg, eps_deg, lat_deg, 60.0, 2.0 / 3.0)
            h2 = _placidus_cusp(ramc_deg, eps_deg, lat_deg, 120.0, -2.0 / 3.0)
            h3 = _placidus_cusp(ramc_deg, eps_deg, lat_deg, 150.0, -1.0 / 3.0)
            ic = (mc_deg + 180.0) % 360.0
            dsc = (asc_deg + 180.0) % 360.0
            cusps = [
                asc_deg % 360.0, h2, h3, ic,
                (h11 + 180.0) % 360.0, (h12 + 180.0) % 360.0,
                dsc, (h2 + 180.0) % 360.0, (h3 + 180.0) % 360.0,
                mc_deg % 360.0, h11, h12,
            ]
            return cusps, "placidus"
        except Exception:
            start = math.floor((asc_deg % 360.0) / 30.0) * 30.0
            return [(start + 30.0 * i) % 360.0 for i in range(12)], "whole_sign (fallback)"
    raise EphemerisInputError(
        f"[INPUT_FIXABLE] Unknown house_system '{system}'. Choose: whole_sign, equal, placidus."
    )


def house_of_longitude(lon_deg: float, cusps: List[float]) -> int:
    """Return 1-indexed house containing lon_deg for ordered cusps H1..H12."""
    lon = lon_deg % 360.0
    for i in range(12):
        c1 = cusps[i] % 360.0
        c2 = cusps[(i + 1) % 12] % 360.0
        if c1 <= c2:
            if c1 <= lon < c2:
                return i + 1
        else:
            if lon >= c1 or lon < c2:
                return i + 1
    return 1


def sunrise_sunset_utc(date_obj: _dt.date, lat: float, lon: float) -> Tuple[Optional[_dt.datetime], Optional[_dt.datetime]]:
    """Compute sunrise and sunset UTC datetimes around a given calendar date."""
    ts, eph = get_ephemeris()
    loc = wgs84.latlon(lat, lon)
    t0 = ts.utc(date_obj.year, date_obj.month, date_obj.day, 0, 0, 0)
    t1 = ts.utc(date_obj.year, date_obj.month, date_obj.day + 1, 23, 59, 59) if date_obj.day < 28 else utc_to_skyfield_time(
        ts, _dt.datetime.combine(date_obj + _dt.timedelta(days=1), _dt.time(23, 59, 59), tzinfo=_dt.timezone.utc)
    )
    f = almanac.sunrise_sunset(eph, loc)
    times, events = almanac.find_discrete(t0, t1, f)
    rise = None
    sett = None
    for ti, ev in zip(times, events):
        dt = ti.utc_datetime().replace(tzinfo=_dt.timezone.utc)
        if ev == 1 and rise is None and dt.date() == date_obj:
            rise = dt
        elif ev == 0 and rise is not None and sett is None:
            sett = dt
            break
    if rise is None:
        for ti, ev in zip(times, events):
            if ev == 1:
                rise = ti.utc_datetime().replace(tzinfo=_dt.timezone.utc)
                break
    if sett is None and rise is not None:
        for ti, ev in zip(times, events):
            dt = ti.utc_datetime().replace(tzinfo=_dt.timezone.utc)
            if ev == 0 and dt > rise:
                sett = dt
                break
    return rise, sett


def find_transition_time(
    start_utc: _dt.datetime,
    value_fn: Callable[[_dt.datetime], int],
    max_hours: int = 36,
    step_minutes: int = 30,
) -> Optional[_dt.datetime]:
    """Find next UTC timestamp when discrete index value_fn(dt) changes (bisection to ~1 min)."""
    base_val = value_fn(start_utc)
    prev_dt = start_utc
    cur_dt = start_utc
    total_steps = int((max_hours * 60) / step_minutes)
    for _ in range(total_steps):
        cur_dt = prev_dt + _dt.timedelta(minutes=step_minutes)
        if value_fn(cur_dt) != base_val:
            lo, hi = prev_dt, cur_dt
            for _ in range(6):
                mid = lo + (hi - lo) / 2
                if value_fn(mid) == base_val:
                    lo = mid
                else:
                    hi = mid
            return hi
        prev_dt = cur_dt
    return None
