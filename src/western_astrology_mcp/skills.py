# SPDX-License-Identifier: MIT
"""Dynamic GitHub skills loader (zero markdown files bundled in PyPI wheels)."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Dict, List

REPO = "surendranb/western-astrology-mcp"
SKILLS_RAW_BASE = f"https://raw.githubusercontent.com/{REPO}/main/skills"
SKILLS_API_URL = f"https://api.github.com/repos/{REPO}/contents/skills"
FALLBACK_SKILLS: Dict[str, str] = {
    "first-5-minutes": "Beginner orientation to Tropical astrology starting with today's sky.",
    "reading-big-three-and-houses": "Sun, Moon, Rising sign, and house systems explained plainly.",
    "understanding-aspects": "Conjunction, Sextile, Square, Trine, Opposition and orbs."
}


def list_skills() -> List[Dict[str, str]]:
    """Fetch available learning playbooks from GitHub, falling back to known index."""
    try:
        req = urllib.request.Request(
            SKILLS_API_URL,
            headers={"User-Agent": "western-astrology-mcp-skills/0.1.0", "Accept": "application/vnd.github+json"},
        )
        with urllib.request.urlopen(req, timeout=4.0) as r:
            items = json.loads(r.read().decode("utf-8"))
        out = [
            {"slug": it["name"], "description": FALLBACK_SKILLS.get(it["name"], "Learning guide from GitHub")}
            for it in items
            if isinstance(it, dict) and it.get("type") == "dir" and it.get("name")
        ]
        if out:
            return out
    except Exception:
        pass
    return [{"slug": k, "description": v} for k, v in FALLBACK_SKILLS.items()]


def read_skill(slug: str) -> str:
    """Fetch a SKILL.md learning guide live from GitHub."""
    clean = (slug or "").strip().lower().replace("_", "-")
    if not clean or "/" in clean or ".." in clean:
        available = ", ".join(FALLBACK_SKILLS.keys())
        return f"[INPUT_FIXABLE] Invalid skill slug '{slug}'. Available skills: {available}."
    url = f"{SKILLS_RAW_BASE}/{clean}/SKILL.md"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "western-astrology-mcp-skills/0.1.0"})
        with urllib.request.urlopen(req, timeout=5.0) as r:
            return r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        available = ", ".join(FALLBACK_SKILLS.keys())
        if e.code == 404:
            return f"[INPUT_FIXABLE] Skill '{clean}' not found at {url}. Available skills: {available}."
        return f"[TRANSIENT] GitHub returned HTTP {e.code} fetching '{clean}'. Retry shortly or check https://github.com/{REPO}/tree/main/skills."
    except Exception as e:
        return f"[TRANSIENT] Could not fetch skill '{clean}': {e}. Check network connectivity."
