from western_astrology_mcp import server
def test_all_server_tools_no_time_shadow():
    assert "Tropical Sky" in server.sky_today()
    assert "Tropical Natal Chart" in server.natal_chart("1985-03-22", timezone="Asia/Kolkata")
    assert "Tropical Natal Chart" in server.natal_chart("1985-03-22", time="09:30", timezone="Asia/Kolkata", lat=10.7725, lon=79.6366)
    assert "Major Aspects" in server.aspect_grid("1985-03-22", timezone="Asia/Kolkata")
    assert "Synastry Aspects" in server.synastry_aspects("1985-03-22", "2027-03-22")
