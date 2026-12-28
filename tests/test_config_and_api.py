import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.db import set_db_path
from app.logs import contains_national_id
from app.settings import load_config
from scripts.generate_logs import generate


def test_unknown_config_key_is_rejected(tmp_path: Path):
    raw = json.loads(Path("config.json").read_text(encoding="utf-8"))
    raw["models"]["not_a_real_key"] = True
    path = tmp_path / "config.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    try:
        load_config(path)
    except SystemExit as exc:
        assert "invalid" in str(exc)
    else:
        raise AssertionError("unknown key was accepted")


def test_pipeline_interval_is_thirty_seconds():
    raw = json.loads(Path("config.json").read_text(encoding="utf-8"))
    assert raw["pipeline"]["log_interval_seconds"] == 30
    assert raw["pipeline"]["page_size"] == 20


def test_national_id_helper():
    assert contains_national_id("my id is 29001011234567")
    assert not contains_national_id("order 1001")


def test_ui_routes_and_crud(tmp_path: Path):
    generate()
    set_db_path(tmp_path / "incidents.db")
    from app.main import app

    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        page = client.get("/")
        assert page.status_code == 200
        assert "Incident triage" in page.text
        assert "Background activity" in page.text
        assert client.get("/static/app.css").status_code == 200
        assert client.get("/static/app.js").status_code == 200
        overview = client.get("/overview")
        assert overview.status_code == 200
        assert "services" in overview.json()
        logs = client.get("/logs", params={"service": "api", "page": 1})
        assert logs.status_code == 200
        latest = client.get("/logs", params={"service": "api", "page": -1})
        assert latest.status_code == 200
        assert latest.json()["page"] == latest.json()["pages"]
        created = client.post("/incidents", json={
            "correlation_id": "ui-1",
            "service": "api",
            "kind": "business",
            "error_type": "Manual",
            "message": "from ui",
            "solution": "watch",
            "priority": "low",
        })
        assert created.status_code == 200
        incident_id = created.json()["id"]
        listed = client.get("/incidents")
        assert listed.status_code == 200
        assert listed.json()["total"] >= 1
        updated = client.put(f"/incidents/id/{incident_id}", json={
            "correlation_id": "ui-1",
            "service": "api",
            "kind": "business",
            "error_type": "Manual",
            "message": "from ui",
            "solution": "edited",
            "priority": "mid",
        })
        assert updated.json()["solution"] == "edited"
        deleted = client.delete(f"/incidents/id/{incident_id}")
        assert deleted.status_code == 200
        pipeline = client.get("/pipeline")
        assert pipeline.status_code == 200
        blocked = client.post("/chat", json={"message": "please check 29001011234567"})
        assert blocked.status_code == 400
    set_db_path(None)
