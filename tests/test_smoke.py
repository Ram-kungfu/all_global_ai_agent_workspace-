"""Full integration smoke test — exercises every major endpoint."""


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert "version" in data


def test_full_flow(client, sample_agent):
    aid = sample_agent["id"]

    # Chat
    r = client.post("/chat", json={
        "agent_id": aid,
        "message": "Hello, mera naam Ravi hai, mujhe appointment chahiye",
    })
    assert r.status_code == 200
    data = r.json()
    session_id = data["session_id"]
    assert session_id
    assert data["reply"]

    # History
    r = client.get(f"/chat/history/{session_id}")
    assert r.status_code == 200
    msgs = r.json()
    assert len(msgs) >= 2
    assert msgs[0]["role"] == "user"

    # Records
    r = client.get(f"/records?agent_id={aid}")
    assert r.status_code == 200
    assert isinstance(r.json(), list)

    # Analytics
    r = client.get("/analytics/overview")
    assert r.status_code == 200
    assert "sessions" in r.json()

    # Knowledge
    r = client.post("/knowledge", json={
        "agent_id": aid,
        "title": "Test info",
        "content": "This is test knowledge content about pricing.",
        "tags": ["test"],
    })
    assert r.status_code == 201
    k_id = r.json()["id"]

    r = client.get(f"/knowledge?agent_id={aid}")
    assert r.status_code == 200
    assert any(k["id"] == k_id for k in r.json())

    r = client.delete(f"/knowledge/{k_id}")
    assert r.status_code == 204


def test_webhook_stub(client):
    """Webhooks endpoint reachable (disabled but not erroring)."""
    r = client.get("/webhooks/status")
    assert r.status_code == 200
    assert "slack_ready" in r.json()


def test_voice_health(client):
    r = client.get("/voice/health")
    assert r.status_code == 200
    assert "voice_ready" in r.json()


def test_whatsapp_status(client):
    r = client.get("/whatsapp/status")
    assert r.status_code == 200
    assert "configured" in r.json()
