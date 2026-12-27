import json
from pathlib import Path

from app.logs import classify, contains_national_id, group_errors, load_events, redact
from scripts.generate_logs import generate

ROOT = Path(__file__).resolve().parents[1]
TEMPLATES = json.loads((ROOT / "scripts" / "log_templates.json").read_text(encoding="utf-8"))


def pii_values():
    values = ["fake-token-123"]
    for person in TEMPLATES["people"]:
        values.extend(person.values())
    return values


def test_generate_is_stable_and_has_17_errors():
    first = generate()
    logs = ROOT / "data" / "logs"
    snapshot = {path.name: path.read_text(encoding="utf-8") for path in logs.iterdir()}
    second = generate()
    again = {path.name: path.read_text(encoding="utf-8") for path in logs.iterdir()}
    assert first["errors"] == 17
    assert second["errors"] == 17
    assert snapshot == again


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
    for service in ("api", "payments", "worker"):
        events, skipped = load_events(service)
        blob.append(json.dumps(events))
        if service == "api":
            assert skipped == 1
    text = "\n".join(blob)
    for value in pii_values():
        assert value not in text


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
