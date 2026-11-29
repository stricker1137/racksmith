from fastapi.testclient import TestClient

from racksmith.api import app


client = TestClient(app)


def test_public_api():
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/v1/presets").json()["27"]["label"] == "HDX 27 gallon"
    design = client.post("/v1/design", json={}).json()
    assert design["units"] == "mm" and design["tote_count"] == 12
    assert client.post("/v1/design", json={"quantity": 121}).status_code == 422
    assert client.post("/v1/design", json={"preset": "57"}).status_code == 422
    assert client.post("/v1/design", content=b" " * 33000).status_code == 413
    assert client.post("/v1/materials", json=design["config"]).json()["lumber"]["count"] > 0
    assert client.post("/v1/export/plans", json={}).content.startswith(b"%PDF")
    assert b"Vertical post" in client.post("/v1/export/cut-list", json={}).content


def test_cad_worker_offline_is_isolated(monkeypatch):
    monkeypatch.delenv("RACKSMITH_CAD_URL", raising=False)
    assert client.post("/v1/cad/fcstd", json={}).status_code == 503
    assert client.post("/v1/design", json={}).status_code == 200
