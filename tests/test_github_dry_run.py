import asyncio
from pathlib import Path

from app.db import save_findings, set_db_path
from app.github_mcp import open_issues, set_force_dry_run
from scripts.generate_logs import generate


def test_dry_run_previews_without_pii(tmp_path: Path):
    generate()
    set_db_path(tmp_path / "incidents.db")
    set_force_dry_run(True)
    save_findings([{
        "service": "payments",
        "error_type": "ProviderTimeout",
        "priority": "high",
        "solution": "Open a provider incident",
        "runbook": "payments-errors.md",
    }])
    result = asyncio.run(open_issues([{"service": "payments", "error_type": "ProviderTimeout"}]))
    set_force_dry_run(False)
    set_db_path(None)
    assert result[0]["status"] == "dry_run"
    blob = str(result)
    assert "mona@example.com" not in blob
    assert "4111111111111111" not in blob
    assert "ProviderTimeout" in result[0]["title"]


def test_issue_can_be_built_from_logs_before_save(tmp_path: Path):
    generate()
    set_db_path(tmp_path / "incidents.db")
    set_force_dry_run(True)
    result = asyncio.run(open_issues([{
        "service": "payments",
        "error_type": "ProviderTimeout",
        "priority": "high",
        "solution": "Open a provider incident",
        "runbook": "payments-errors.md",
    }]))
    set_force_dry_run(False)
    set_db_path(None)
    assert result[0]["status"] == "dry_run"
    assert "ProviderTimeout" in result[0]["title"]
