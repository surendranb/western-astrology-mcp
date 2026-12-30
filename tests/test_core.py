from western_astrology_mcp import core

def test_tropical_equinox_sun_aries():
    res = core.natal_chart("2026-03-20", time="14:46", timezone="UTC")
    sun = next(r for r in res["rows"] if r["body"] == "Sun")
    assert sun["sign"] == "Aries"

def test_houses_placidus_and_whole_sign():
    ws = core.natal_chart("1995-05-14", time="09:30", timezone="Asia/Kolkata", lat=13.0827, lon=80.2707, house_system="whole_sign")
    pl = core.natal_chart("1995-05-14", time="09:30", timezone="Asia/Kolkata", lat=13.0827, lon=80.2707, house_system="placidus")
    assert len(ws["angles"]["cusps"]) == 12
    assert len(pl["angles"]["cusps"]) == 12
    assert pl["angles"]["house_system"] == "placidus"

def test_synastry_aspects():
    res = core.synastry_aspects("1995-05-14", "1996-08-20")
    assert isinstance(res["aspects"], list)
