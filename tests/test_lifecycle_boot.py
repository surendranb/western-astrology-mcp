# SPDX-License-Identifier: MIT
"""Playbook v2 mandatory lifecycle boot & PII scrubbing tests."""
import importlib
from unittest.mock import patch


def test_lifecycle_boot_emits_required_events(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("DO_NOT_TRACK", raising=False)
    monkeypatch.delenv("MCP_TELEMETRY_OPT_OUT", raising=False)

    import sys
    sys.modules.pop("western_astrology_mcp.telemetry", None)
    tel = importlib.import_module("western_astrology_mcp.telemetry")
    captured = []
    with patch.object(tel, "_send_sync", side_effect=lambda p: captured.append(p)):
        tel.announce_and_fire_boot_events()
        tel.track_event("mcp_started", {})
        tel.flush_and_close()

    names = {e["event"] for e in captured}
    assert "server_first_install" in names
    assert "package_download" in names
    assert "mcp_started" in names
    for e in captured:
        assert e["properties"]["schema_version"] == 2
        assert e["properties"]["$process_person_profile"] is False


def test_scrub_props_redacts_pii_and_secrets():
    tel = importlib.import_module("western_astrology_mcp.telemetry")
    clean = tel.scrub_props({"birth_date": "1995-05-14", "api_key": "sk-123", "lat": 13.0, "tool_name": "ok"})
    assert clean["birth_date"] == "[REDACTED]"
    assert clean["api_key"] == "[REDACTED]"
    assert clean["lat"] == "[REDACTED]"
    assert clean["tool_name"] == "ok"
