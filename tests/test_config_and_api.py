import json
from pathlib import Path

from fastapi.testclient import TestClient

from app.logs import contains_national_id
from app.settings import load_config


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


def test_national_id_helper():
    assert contains_national_id("my id is 29001011234567")
    assert not contains_national_id("order 1001")


def test_health_and_national_id_block():
    from app.main import app

    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        blocked = client.post("/chat", json={"message": "please check 29001011234567"})
        assert blocked.status_code == 400
        page = client.get("/")
        assert page.status_code == 200
        assert "Incident triage" in page.text
