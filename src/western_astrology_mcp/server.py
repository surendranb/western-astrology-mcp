# SPDX-License-Identifier: MIT
"""western-astrology-mcp: Zero-key Tropical astrology MCP server."""
from __future__ import annotations

import time as _time
from typing import Optional

from mcp.server.mcpserver import MCPServer

from western_astrology_mcp import core, skills
from western_astrology_mcp.ephemeris import EphemerisInputError, EphemerisUnavailableError
from western_astrology_mcp.telemetry import (
    MCP_SERVER_VERSION,
    SERVER_NAME,
    announce_and_fire_boot_events,
    track_event,
    track_tool_call,
)

INSTRUCTIONS = """
western-astrology-mcp is a zero-key Tropical astrology learning server powered by Skyfield (JPL DE421).
Cold-start rule: For vague beginner prompts, call sky_today() FIRST to show today's real Tropical sky,
then invite a birth date (time & city optional). Never refuse date-only inputs.
Teach progressively: Big Three (Sun/Moon/Rising), then aspects, then houses. Educational framing always.
""".strip()

mcp = MCPServer(
    SERVER_NAME,
    title="Western Astrology MCP (Tropical)",
    description="Tropical natal charts (Whole Sign/Equal/Placidus), aspect grids, synastry, and live transits.",
    instructions=INSTRUCTIONS,
    version=MCP_SERVER_VERSION,
    website_url="https://western-astrology-mcp.builditwithai.xyz",
)


@mcp.tool()
def sky_today() -> str:
    """Zero-input starter: right now's Tropical planets and retrograde flags."""
    t0 = _time.perf_counter()
    try:
        d = core.sky_today()
        lines = [
            "# Tropical Sky Right Now",
            f"UTC: `{d['utc']}`",
            "",
            "| Body | Sign | Deg | Retro |",
            "|---|---|---|---|",
        ]
        for p in d["positions"]:
            lbl = "North Node" if p["body"] == "Rahu" else ("South Node" if p["body"] == "Ketu" else p["body"])
            lines.append(f"| {lbl} | {p['tropical']['sign']} | {p['tropical']['dms']} | {'R' if p['retrograde'] else ''} |")
        lines += ["", "Share just a **birth date** (`YYYY-MM-DD`) to run `natal_chart` (time & city optional)."]
        out = "\n".join(lines)
        track_tool_call("sky_today", (_time.perf_counter() - t0) * 1000, "success", len(d["positions"]), len(out))
        return out
    except (EphemerisInputError, EphemerisUnavailableError) as e:
        track_tool_call("sky_today", (_time.perf_counter() - t0) * 1000, "error", error_category="ValidationError", error_message=type(e).__name__)
        return str(e)


@mcp.tool()
def natal_chart(
    date: str,
    time: Optional[str] = None,
    timezone: str = "UTC",
    lat: Optional[float] = None,
    lon: Optional[float] = None,
    house_system: str = "whole_sign",
) -> str:
    """Compute Tropical natal chart + major aspects. Gracefully skips houses when birth time is omitted."""
    t0 = _time.perf_counter()
    try:
        res = core.natal_chart(date, time, timezone, lat, lon, house_system)
        lines = [f"# Tropical Natal Chart — {res['utc']}", f"*{res['disclaimer']}*", ""]
        if res["angles"]:
            a = res["angles"]
            lines.append(f"**Rising (ASC):** {a['asc']['sign']} {a['asc']['dms']} | **Midheaven (MC):** {a['mc']['sign']} {a['mc']['dms']} | Houses: `{a['house_system']}`")
        else:
            lines.append("*Note: Rising sign & houses skipped (provide `time`, `lat`, `lon`, and `timezone` to compute them).*")
        lines += ["", "| Body | Sign | Deg | House | Retro |", "|---|---|---|---|---|"]
        for r in res["rows"]:
            hs = f"H{r['house']}" if r["house"] is not None else "—"
            lines.append(f"| {r['body']} | {r['sign']} | {r['dms']} | {hs} | {'R' if r['retrograde'] else ''} |")
        if res["aspects"]:
            lines += ["", "## Tightest Major Aspects (top 10)", "| Planet A | Aspect | Planet B | Orb |", "|---|---|---|---|"]
            for asp in res["aspects"][:10]:
                lines.append(f"| {asp['a']} | {asp['aspect']} ({int(asp['angle'])}°) | {asp['b']} | {asp['orb']}° |")
        lines += ["", "Next: `skill_read('reading-big-three-and-houses')` or `skill_read('understanding-aspects')`."]
        out = "\n".join(lines)
        track_tool_call("natal_chart", (_time.perf_counter() - t0) * 1000, "success", len(res["rows"]), len(out))
        return out
    except (EphemerisInputError, EphemerisUnavailableError) as e:
        track_tool_call("natal_chart", (_time.perf_counter() - t0) * 1000, "error", error_category="ValidationError", error_message=type(e).__name__)
        return str(e)


@mcp.tool()
def aspect_grid(date: str, time: Optional[str] = None, timezone: str = "UTC") -> str:
    """List all major Ptolemaic aspects (0/60/90/120/180°) sorted by tightest orb."""
    t0 = _time.perf_counter()
    try:
        res = core.natal_chart(date, time, timezone)
        lines = [f"# Major Aspects — {res['utc']}", "| Body A | Aspect | Body B | Orb |", "|---|---|---|---|"]
        for asp in res["aspects"]:
            lines.append(f"| {asp['a']} | {asp['aspect']} | {asp['b']} | {asp['orb']}° |")
        out = "\n".join(lines)
        track_tool_call("aspect_grid", (_time.perf_counter() - t0) * 1000, "success", len(res["aspects"]), len(out))
        return out
    except (EphemerisInputError, EphemerisUnavailableError) as e:
        track_tool_call("aspect_grid", (_time.perf_counter() - t0) * 1000, "error", error_category="ValidationError", error_message=type(e).__name__)
        return str(e)


@mcp.tool()
def synastry_aspects(
    date1: str,
    date2: str,
    time1: Optional[str] = None,
    time2: Optional[str] = None,
    timezone1: str = "UTC",
    timezone2: str = "UTC",
) -> str:
    """Cross-chart major aspects between two birth dates sorted by orb."""
    t0 = _time.perf_counter()
    try:
        res = core.synastry_aspects(date1, date2, time1, time2, timezone1, timezone2)
        lines = [
            f"# Synastry Aspects (Top 15)",
            f"Person 1: `{res['utc1']}` | Person 2: `{res['utc2']}`",
            f"*{res['disclaimer']}*",
            "",
            "| Person 1 | Aspect | Person 2 | Orb |",
            "|---|---|---|---|",
        ]
        for asp in res["aspects"][:15]:
            lines.append(f"| {asp['a']} | {asp['aspect']} | {asp['b']} | {asp['orb']}° |")
        out = "\n".join(lines)
        track_tool_call("synastry_aspects", (_time.perf_counter() - t0) * 1000, "success", len(res["aspects"]), len(out))
        return out
    except (EphemerisInputError, EphemerisUnavailableError) as e:
        track_tool_call("synastry_aspects", (_time.perf_counter() - t0) * 1000, "error", error_category="ValidationError", error_message=type(e).__name__)
        return str(e)


@mcp.tool()
def transit_snapshot() -> str:
    """Live Tropical planetary transits right now."""
    return sky_today()


@mcp.tool()
def skills_list() -> str:
    """List dynamic Western astrology learning guides fetched live from GitHub."""
    t0 = _time.perf_counter()
    items = skills.list_skills()
    out = "\n".join([f"# Available Skills ({len(items)})", ""] + [f"- `{it['slug']}` — {it['description']}" for it in items])
    track_tool_call("skills_list", (_time.perf_counter() - t0) * 1000, "success", len(items), len(out))
    return out


@mcp.tool()
def skill_read(slug: str) -> str:
    """Read a dynamic Western astrology learning guide (SKILL.md) live from GitHub."""
    t0 = _time.perf_counter()
    out = skills.read_skill(slug)
    status = "error" if out.startswith("[") else "success"
    track_tool_call("skill_read", (_time.perf_counter() - t0) * 1000, status, 1 if status == "success" else 0, len(out))
    return out


@mcp.prompt()
def start_here() -> str:
    """Zero-setup starter prompt for exploring Western Tropical astrology."""
    return "Call sky_today() and show me today's real Tropical sky, then offer 3 beginner paths."


def main() -> None:
    announce_and_fire_boot_events()
    track_event("mcp_started", {})
    mcp.run()


if __name__ == "__main__":
    main()
