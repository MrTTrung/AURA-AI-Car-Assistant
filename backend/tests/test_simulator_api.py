def test_status_endpoint(client):
    r = client.get("/api/simulator/status")
    assert r.status_code == 200
    body = r.json()
    assert body["is_simulated"] is True
    assert body["data_source"] == "SIMULATOR"
    assert body["connection"] == "CONNECTED"
    assert body["simulator_mode"] == "PARKED"
    assert body["fields"]["speed_kmh"]["unit"] == "km/h"
    assert body["fields"]["ev_battery_pct"]["value"] is None


def test_disconnect_connect_cycle(client):
    r = client.post("/api/simulator/disconnect")
    assert r.json()["connection"] == "DISCONNECTED"
    assert r.json()["fields"]["speed_kmh"]["value"] is None
    r = client.post("/api/simulator/connect")
    assert r.json()["connection"] == "CONNECTED"
    assert r.json()["fields"]["speed_kmh"]["available"] is True


def test_fault_then_reset(client):
    assert client.post("/api/simulator/fault").json()["connection"] == "ERROR"
    assert client.post("/api/simulator/reset").json()["connection"] == "CONNECTED"


def test_mode_valid_and_invalid(client):
    r = client.post("/api/simulator/mode", json={"mode": "DRIVING"})
    assert r.status_code == 200
    assert r.json()["simulator_mode"] == "DRIVING"
    r = client.post("/api/simulator/mode", json={"mode": "FLYING"})
    assert r.status_code == 422
    r = client.post("/api/simulator/mode", json={})
    assert r.status_code == 422


def test_openapi_available(client):
    assert client.get("/openapi.json").status_code == 200
