"""Agent CRUD tests."""


def _make_payload(id_suffix="1", **overrides):
    payload = {
        "id": f"agent_test_{id_suffix}",
        "name": f"Test Agent {id_suffix}",
        "purpose": "testing",
        "system_prompt": "You are a test agent, respond politely to every message.",
        "languages": ["Hindi", "English"],
        "rules": ["Be polite"],
        "escalation": {"keywords": ["manager"]},
        "custom_slots": {"caller_name": "Name", "needs_human": "true if escalated"},
        "use_rag": False,
    }
    payload.update(overrides)
    return payload


def test_create_and_get(client):
    payload = _make_payload("create")
    client.delete(f"/agents/{payload['id']}")
    r = client.post("/agents", json=payload)
    assert r.status_code == 201
    created = r.json()
    assert created["id"] == payload["id"]
    assert created["rules"] == payload["rules"]

    r = client.get(f"/agents/{payload['id']}")
    assert r.status_code == 200
    assert r.json()["id"] == payload["id"]


def test_duplicate_id_rejected(client):
    payload = _make_payload("dup")
    client.delete(f"/agents/{payload['id']}")
    assert client.post("/agents", json=payload).status_code == 201
    r = client.post("/agents", json=payload)
    assert r.status_code == 400


def test_invalid_id_rejected(client):
    payload = _make_payload("bad", id="Bad ID With Spaces")
    r = client.post("/agents", json=payload)
    assert r.status_code == 422


def test_short_prompt_rejected(client):
    payload = _make_payload("short", system_prompt="short")
    r = client.post("/agents", json=payload)
    assert r.status_code == 422


def test_update_agent(client):
    payload = _make_payload("update")
    client.delete(f"/agents/{payload['id']}")
    client.post("/agents", json=payload)

    r = client.patch(f"/agents/{payload['id']}", json={
        "name": "Updated Name",
        "rules": ["Updated rule"],
    })
    assert r.status_code == 200
    data = r.json()
    assert data["name"] == "Updated Name"
    assert data["rules"] == ["Updated rule"]


def test_delete_agent(client):
    payload = _make_payload("delete")
    client.delete(f"/agents/{payload['id']}")
    client.post("/agents", json=payload)

    r = client.delete(f"/agents/{payload['id']}")
    assert r.status_code == 204

    r = client.get(f"/agents/{payload['id']}")
    assert r.status_code == 404
