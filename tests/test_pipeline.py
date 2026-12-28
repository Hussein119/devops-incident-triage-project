import asyncio
import json
from pathlib import Path

from app.db import get_cursor, list_incidents, list_pages, set_db_path
from app.github_mcp import set_force_dry_run
from app.pipeline import parse_findings, triage_available, triage_page
from scripts.generate_logs import generate


class FakeModel:
    def __init__(self) -> None:
        self.calls = 0

    def invoke(self, prompt: str):
        self.calls += 1
        findings = []
        if "ProviderTimeout" in prompt:
            findings.append({
                "service": "payments",
                "error_type": "ProviderTimeout",
                "priority": "high",
                "solution": "Open a provider incident",
                "runbook": "payments-errors.md",
            })
        if "CardDeclined" in prompt:
            findings.append({
                "service": "payments",
                "error_type": "CardDeclined",
                "priority": "mid",
                "solution": "Ask for another card",
                "runbook": "business-errors.md",
            })
        if "ConnectionPoolExhausted" in prompt:
            findings.append({
                "service": "api",
                "error_type": "ConnectionPoolExhausted",
                "priority": "high",
                "solution": "Scale the api",
                "runbook": "api-latency.md",
            })
        if "KeyError" in prompt or "user_id" in prompt:
            findings.append({
                "service": "api",
                "error_type": "KeyError",
                "priority": "high",
                "solution": "Fix the missing field",
                "runbook": "",
            })
        if "InvalidAmount" in prompt:
            findings.append({
                "service": "api",
                "error_type": "InvalidAmount",
                "priority": "low",
                "solution": "Reject the request",
                "runbook": "business-errors.md",
            })
        if "OrderNotPayable" in prompt:
            findings.append({
                "service": "api",
                "error_type": "OrderNotPayable",
                "priority": "low",
                "solution": "Check order status",
                "runbook": "business-errors.md",
            })
        if "NoSpaceLeft" in prompt:
            findings.append({
                "service": "worker",
                "error_type": "NoSpaceLeft",
                "priority": "high",
                "solution": "Run log cleanup",
                "runbook": "disk-full.md",
            })
        if "InsufficientFunds" in prompt:
            findings.append({
                "service": "payments",
                "error_type": "InsufficientFunds",
                "priority": "low",
                "solution": "Ask the customer to top up",
                "runbook": "business-errors.md",
            })
        if "DuplicatePayment" in prompt:
            findings.append({
                "service": "payments",
                "error_type": "DuplicatePayment",
                "priority": "low",
                "solution": "Do not charge again",
                "runbook": "business-errors.md",
            })
        return type("Msg", (), {"content": json.dumps({"findings": findings})})()


def test_parse_findings_reads_json_block():
    text = '```json\n{"findings":[{"service":"api","error_type":"KeyError","priority":"high","solution":"fix","runbook":""}]}\n```'
    rows = parse_findings(text)
    assert rows[0]["error_type"] == "KeyError"


def test_one_llm_call_per_error_page_then_save(tmp_path: Path):
    generate()
    set_db_path(tmp_path / "incidents.db")
    set_force_dry_run(True)
    model = FakeModel()
    first = asyncio.run(triage_page("payments", model=model))
    pages = list_pages()
    set_force_dry_run(False)
    set_db_path(None)
    assert first is not None
    assert model.calls == (1 if first["llm_called"] else 0)
    assert pages[0]["service"] == "payments"
    if first["llm_called"]:
        assert first["saved"]["saved"] >= 1


def test_pipeline_saves_after_github_and_pages(tmp_path: Path):
    generate()
    set_db_path(tmp_path / "incidents.db")
    set_force_dry_run(True)
    model = FakeModel()
    result = asyncio.run(triage_available(model=model))
    rows = list_incidents()
    payments_cursor = get_cursor("payments")
    set_force_dry_run(False)
    set_db_path(None)
    assert result["llm_calls"] == model.calls
    assert result["llm_calls"] >= 1
    assert len(rows) == 17
    assert payments_cursor > 0
    blob = json.dumps(rows)
    assert "mona@example.com" not in blob
    assert any(row["priority"] == "high" for row in rows)
    assert any(row.get("llm_response") for row in rows)
