"""End-to-end API tests against a temporary SQLite database."""
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


SIM = {"name": "Sim A", "vpn_type": "wireguard", "mode": "simulated", "interface": "wg0",
       "endpoint_host": "vpn.example.net", "endpoint_port": 51820, "tunnel_peer_ip": "10.8.0.1",
       "sim_scenario": "healthy"}


def test_empty_state(client):
    assert client.get("/api/clients").json() == []
    s = client.get("/api/summary").json()
    assert s["total"] == 0 and s["avg_latency_ms"] is None


def test_create_and_check(client):
    r = client.post("/api/clients", json=SIM)
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["status"] == "connected" and c["mode"] == "simulated"
    assert c["last_checked_at"] is not None

    run = client.post(f"/api/clients/{c['id']}/check").json()
    assert run["simulated"] is True and run["trigger"] == "manual"
    assert client.get(f"/api/clients/{c['id']}/runs/latest").json()["id"] == run["id"]

    events = client.get("/api/events", params={"client_id": c["id"]}).json()
    assert events[0]["event_type"] == "connected"
    assert events[0]["simulated"] is True

    s = client.get("/api/summary").json()
    assert s["total"] == 1 and s["connected"] == 1


def test_duplicate_name(client):
    assert client.post("/api/clients", json=SIM).status_code == 409


def test_validation_blocks_argument_injection(client):
    bad = {**SIM, "name": "evil", "endpoint_host": "-c 1000 x", "interface": "--help"}
    assert client.post("/api/clients", json=bad).status_code == 422


def test_disconnect_connect_history(client):
    cid = client.get("/api/clients").json()[0]["id"]
    assert client.post(f"/api/clients/{cid}/disconnect").json()["status"] == "disconnected"
    assert client.post(f"/api/clients/{cid}/connect").json()["status"] == "connected"
    types = [e["event_type"] for e in client.get("/api/events", params={"client_id": cid}).json()]
    assert types[:3] == ["connected", "connect_attempt", "disconnected"]


def test_failed_connect_logged(client):
    c = client.post("/api/clients", json={**SIM, "name": "Down", "sim_scenario": "endpoint_down"}).json()
    client.post(f"/api/clients/{c['id']}/connect")
    ev = client.get("/api/events", params={"client_id": c["id"], "event_type": "connect_failed"}).json()
    assert ev and ev[0]["error"]


def test_real_mode_control_disabled(client):
    c = client.post("/api/clients", json={"name": "Real", "vpn_type": "wireguard",
                                          "interface": "vpndoc9"}).json()
    assert c["mode"] == "real" and c["status"] == "disconnected"
    assert client.post(f"/api/clients/{c['id']}/connect").status_code == 403


def test_patch_and_delete(client):
    cid = client.get("/api/clients").json()[0]["id"]
    r = client.patch(f"/api/clients/{cid}", json={"sim_scenario": "high_latency"})
    assert r.status_code == 200 and r.json()["sim_scenario"] == "high_latency"
    assert client.patch(f"/api/clients/{cid}", json={"sim_scenario": "nope"}).status_code == 422
    assert client.delete(f"/api/clients/{cid}").status_code == 204
    assert client.get(f"/api/clients/{cid}").status_code == 404
