import json
from pathlib import Path

from app.logs import classify, contains_national_id, group_errors, load_events, paginate_events, parse_log_text, redact, redact_text
from scripts.generate_logs import generate

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = json.loads((ROOT / "logsim" / "templates.json").read_text(encoding="utf-8"))


def pii_values():
    values = ["fake-token-123"]
    for person in TEMPLATES["people"]:
        values.extend(person.values())
    return values


def test_generate_is_stable_and_has_17_errors():
    first = generate()
    logs = ROOT / "data" / "logs"
    snapshot = {path.name: path.read_text(encoding="utf-8") for path in logs.iterdir() if path.suffix in {".log", ".json"}}
    second = generate()
    again = {path.name: path.read_text(encoding="utf-8") for path in logs.iterdir() if path.suffix in {".log", ".json"}}
    assert first["errors"] == 17
    assert second["errors"] == 17
    assert snapshot == again
    assert "app.log" in snapshot
    assert "truth.json" in snapshot
    assert "api.log" not in snapshot
    app_log = (logs / "app.log").read_text(encoding="utf-8")
    assert "Spring Boot" in app_log
    assert "Starting ApiApplication" in app_log
    assert "Starting PaymentApplication" in app_log
    assert "Starting WorkerApplication" in app_log
    assert "--- [api-service]" in app_log
    assert "Incoming request" in app_log
    assert "Completed request" in app_log
    assert "requestBody=" in app_log
    assert "responseBody=" in app_log
    assert "POST /orders" in app_log
    assert "POST /pay" in app_log
    assert "POST /jobs/cleanup" in app_log
    assert not (logs / "api.log").exists()


def test_spring_line_parses():
    sample = (
        "2026-12-28T01:05:22.519+02:00 ERROR 18492 --- [payments-service] [nio-8081-exec-1] "
        "c.e.payments.service.PaymentService             : Payment gateway timeout correlationId=corr-pay-0007 "
        "orderId=98123 userId=4029 status=504 path=/pay\n"
        "java.net.SocketTimeoutException: Read timed out\n"
        "\tat java.base/sun.nio.ch.NioSocketImpl.timedRead(NioSocketImpl.java:278)\n"
    )
    events, skipped = parse_log_text(sample, "payments")
    assert skipped == 0
    assert events[0]["correlation_id"] == "corr-pay-0007"
    assert events[0]["error_type"] == "ProviderTimeout"
    assert classify(events[0]) == "exception"
    assert "SocketTimeoutException" in events[0]["stack"]


def test_classify_matches_truth():
    generate()
    truth = json.loads((ROOT / "data" / "logs" / "truth.json").read_text(encoding="utf-8"))
    by_id = {}
    for service in ("api", "payments", "worker"):
        events, _skipped = load_events(service)
        for event in events:
            by_id[(service, event.get("correlation_id"))] = classify(event)
    for row in truth:
        assert by_id[(row["service"], row["correlation_id"])] == row["kind"]


def test_redaction_removes_generated_pii():
    generate()
    blob = []
    skipped_seen = None
    for service in ("api", "payments", "worker"):
        events, skipped = load_events(service)
        blob.append(json.dumps(events))
        skipped_seen = skipped
        assert events
        assert all(event.get("service") == service for event in events)
    assert skipped_seen == 1
    text = "\n".join(blob)
    for value in pii_values():
        assert value not in text


def test_name_redaction_is_idempotent():
    once = redact_text("name=Mona Hassan email=mona@example.com phone=010 1234 5678")
    twice = redact_text(once)
    assert "Mona Hassan" not in twice
    assert "email=" in twice
    assert twice.startswith("name=[REDACTED] email=")


def test_national_id_is_checked_before_cards():
    cleaned = redact({"national_id": "29001011234567", "card_number": "4111111111111111"})
    assert cleaned["national_id"] == "[REDACTED_NATIONAL_ID]"
    assert "34567" not in cleaned["national_id"]
    assert contains_national_id("id 29001011234567")


def test_group_errors_counts():
    generate()
    payments = {item["error_type"]: item["count"] for item in group_errors("payments") if "error_type" in item}
    assert payments["ProviderTimeout"] == 4
    assert payments["CardDeclined"] == 3


def test_paginate_events():
    generate()
    first = paginate_events("api", page=1, page_size=5)
    second = paginate_events("api", page=2, page_size=5)
    assert first["page_size"] == 5
    assert len(first["events"]) == 5
    assert first["events"][0]["raw"] != second["events"][0]["raw"]
    assert first["pages"] >= 2
