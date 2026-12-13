"""Document upload tests."""
import io


def test_upload_txt(client, sample_agent):
    aid = sample_agent["id"]
    content = (
        b"Our clinic is open Monday to Friday, 10 AM to 6 PM. "
        b"Saturday 10 AM to 2 PM. Sunday closed. "
        b"Consultation fee is 500 rupees. Dr Sharma is available on weekdays. "
        b"We accept cash, UPI, and cards. Please bring your ID."
    )
    files = {"file": ("info.txt", io.BytesIO(content), "text/plain")}
    data = {"agent_id": aid}

    r = client.post("/documents", data=data, files=files)
    assert r.status_code == 201, r.text
    doc = r.json()
    assert doc["status"] == "ready"
    assert doc["chunk_count"] >= 1

    # List
    r = client.get(f"/documents?agent_id={aid}")
    assert r.status_code == 200
    assert any(d["id"] == doc["id"] for d in r.json())

    # Delete
    r = client.delete(f"/documents/{doc['id']}")
    assert r.status_code == 204


def test_upload_unsupported_type(client, sample_agent):
    files = {"file": ("evil.exe", io.BytesIO(b"MZ..."), "application/octet-stream")}
    r = client.post("/documents",
                    data={"agent_id": sample_agent["id"]}, files=files)
    assert r.status_code == 400


def test_upload_no_agent(client):
    files = {"file": ("info.txt", io.BytesIO(b"some content"), "text/plain")}
    r = client.post("/documents", data={"agent_id": ""}, files=files)
    assert r.status_code in (400, 422)
