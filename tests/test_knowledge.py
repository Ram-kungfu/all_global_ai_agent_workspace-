"""Knowledge base tests."""


def test_add_and_list(client, sample_agent):
    aid = sample_agent["id"]
    r = client.post("/knowledge", json={
        "agent_id": aid,
        "title": "Pricing",
        "content": "Our pricing starts at ₹500 per consultation.",
        "tags": ["pricing", "fees"],
    })
    assert r.status_code == 201
    k = r.json()
    assert k["title"] == "Pricing"

    r = client.get(f"/knowledge?agent_id={aid}")
    assert r.status_code == 200
    ids = [x["id"] for x in r.json()]
    assert k["id"] in ids

    client.delete(f"/knowledge/{k['id']}")


def test_add_short_content_rejected(client, sample_agent):
    r = client.post("/knowledge", json={
        "agent_id": sample_agent["id"],
        "title": "x",
        "content": "a",  # too short (min 5)
        "tags": [],
    })
    assert r.status_code == 422


def test_delete_nonexistent(client):
    r = client.delete("/knowledge/9999999")
    assert r.status_code == 404
