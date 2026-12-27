import json
from pathlib import Path

from app.db import list_incidents, save_findings, set_db_path
from app.tools import calculator, get_service_status, read_logs, restart_service, scale_service
from scripts.generate_logs import generate


def test_save_twice_does_not_duplicate(tmp_path: Path):
    generate()
    set_db_path(tmp_path / "incidents.db")
    finding = [{
        "service": "payments",
        "error_type": "ProviderTimeout",
        "priority": "high",
        "solution": "Open a provider incident",
        "runbook": "payments-errors.md",
    }]
    first = save_findings(finding)
    second = save_findings(finding)
    rows = list_incidents(service="payments")
    set_db_path(None)
    assert first["saved"] == 4
    assert second["saved"] == 4
    assert len(rows) == 4
    blob = json.dumps(rows)
    assert "mona@example.com" not in blob
    assert "4111111111111111" not in blob


def test_tools_without_a_model():
    generate()
    status = json.loads(get_service_status.invoke({"service": "api"}))
    assert status["env"] == "prod"
    assert "logs" not in status
    assert "unknown service" in get_service_status.invoke({"service": "billing"})
    logs = read_logs.invoke({"service": "payments", "lines": 5})
    assert "mona@example.com" not in logs
    assert "now has 4 replicas" in scale_service.invoke({"service": "worker", "replicas": 4})
    assert "restart simulated" in restart_service.invoke({"service": "api"})
    assert calculator.invoke({"expression": "2 + 2"}) == "4"
