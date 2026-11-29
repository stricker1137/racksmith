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


def test_workbench_fit_returns_a_valid_design_and_reports_impossible_rooms():
    fitted = client.post("/v1/workbench-fit", json={})
    assert fitted.status_code == 200
    assert fitted.json()["tote_count"] == 12
    assert client.post("/v1/design", json=fitted.json()["config"]).json() == fitted.json()
    assert client.post("/v1/workbench-fit", json={"depth": 20}).status_code == 422


def test_legacy_design_upgrades_worktop_depth_and_mixed_shelf_override():
    legacy = {
        "version": 1, "storage": "mixed", "quantity": 4, "shelves": {"depth": 20, "levels": 2},
        "bench": {"enabled": True, "height": 48, "depth": 34, "overhang": 0.75},
    }
    result = client.post("/v1/design", json=legacy)
    assert result.status_code == 200
    manifest = result.json()
    config = manifest["config"]
    assert config["version"] == 2
    assert config["bench"]["depth"] == 34.75
    assert config["shelves"]["mixed_depth"] == 20
    assert client.post("/v1/design", json=config).json() == manifest
