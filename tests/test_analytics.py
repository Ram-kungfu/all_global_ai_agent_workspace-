"""Analytics endpoint tests."""


def test_overview(client):
    r = client.get("/analytics/overview")
    assert r.status_code == 200
    data = r.json()
    assert "agents" in data
    assert "sessions" in data
    assert "escalation_rate" in data


def test_daily(client):
    r = client.get("/analytics/daily?days=7")
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 7
    assert "date" in rows[0]


def test_agents(client):
    r = client.get("/analytics/agents")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_escalations(client):
    r = client.get("/analytics/escalations")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_all_bundle(client):
    r = client.get("/analytics/all?days=30")
    assert r.status_code == 200
    data = r.json()
    assert all(k in data for k in ("overview", "daily", "agents", "escalations", "activity"))
