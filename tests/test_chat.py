"""Chat pipeline tests (offline mode — no LLM key)."""


def test_chat_creates_session_and_record(client, sample_agent):
    aid = sample_agent["id"]
    r = client.post("/chat", json={
        "agent_id": aid,
        "message": "Mera naam Ravi hai, phone 9876543210, mujhe appointment chahiye",
    })
    assert r.status_code == 200
    data = r.json()
    assert data["session_id"].startswith("sess_")
    assert data["reply"]
    assert "extracted_slots" in data
    assert "webhook_status" in data


def test_chat_invalid_agent(client):
    r = client.post("/chat", json={
        "agent_id": "does_not_exist_xyz",
        "message": "hello",
    })
    assert r.status_code == 400


def test_chat_empty_message(client, sample_agent):
    r = client.post("/chat", json={
        "agent_id": sample_agent["id"],
        "message": "",
    })
    assert r.status_code == 422


def test_chat_session_continuity(client, sample_agent):
    aid = sample_agent["id"]
    r1 = client.post("/chat", json={"agent_id": aid, "message": "First message"})
    sid = r1.json()["session_id"]

    r2 = client.post("/chat", json={
        "agent_id": aid,
        "session_id": sid,
        "message": "Second message",
    })
    assert r2.status_code == 200
    assert r2.json()["session_id"] == sid

    r = client.get(f"/chat/history/{sid}")
    msgs = r.json()
    # 2 user + 2 assistant = 4
    assert len(msgs) >= 4
