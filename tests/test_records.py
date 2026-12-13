"""Records CRUD tests."""


def test_create_record(client, sample_agent):
    r = client.post("/records", json={
        "agent_id": sample_agent["id"],
        "caller_name": "Ravi Test",
        "phone": "9876543210",
        "address": "Delhi",
        "summary": "Test request",
        "needs_human": False,
    })
    assert r.status_code == 201
    assert r.json()["caller_name"] == "Ravi Test"


def test_list_records(client, sample_agent):
    r = client.get(f"/records?agent_id={sample_agent['id']}")
    assert r.status_code == 200
    assert isinstance(r.json(), list)


def test_escalation_flag(client, sample_agent):
    r = client.post("/records", json={
        "agent_id": sample_agent["id"],
        "caller_name": "Escalation Test",
        "phone": "9999999999",
        "summary": "Need manager",
        "needs_human": True,
    })
    assert r.status_code == 201
    assert r.json()["needs_human"] is True
