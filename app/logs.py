"""Parse, redact, classify and group service logs. Raw files are opened only here."""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from app.settings import config, resolve

EG_MOBILE = r"(?<!\d)01[0125][\s-]?\d{4}[\s-]?\d{4}(?!\d)"
EG_NATIONAL_ID = r"(?<!\d)[23]\d{13}(?!\d)"
EMAIL = r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"
CARD = r"(?<!\d)(?:\d[ -]*?){13,19}(?!\d)"
SECRET_KEYS = {"authorization", "password", "token", "cvv", "name"}

NATIONAL_ID_RE = re.compile(EG_NATIONAL_ID)
MOBILE_RE = re.compile(EG_MOBILE)
EMAIL_RE = re.compile(EMAIL)
CARD_RE = re.compile(CARD)


def contains_national_id(text: str) -> bool:
    return bool(NATIONAL_ID_RE.search(text or ""))


def _mask_card(match: re.Match[str]) -> str:
    digits = re.sub(r"\D", "", match.group(0))
    if len(digits) < 13:
        return match.group(0)
    return f"**** **** **** {digits[-4:]}"


def redact_text(text: str) -> str:
    text = NATIONAL_ID_RE.sub("[REDACTED_NATIONAL_ID]", text)
    text = CARD_RE.sub(_mask_card, text)
    text = MOBILE_RE.sub("[REDACTED_MOBILE]", text)
    text = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    return text


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            if str(key).lower() in SECRET_KEYS:
                cleaned[key] = "[REDACTED]"
            else:
                cleaned[key] = redact(item)
        return cleaned
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return redact_text(value)
    return value


def logs_dir() -> Path:
    return resolve(config.paths.logs)


def load_events(service: str) -> tuple[list[dict], int]:
    path = logs_dir() / f"{service}.jsonl"
    if not path.exists():
        raise FileNotFoundError(f"No log file for service {service}")
    events: list[dict] = []
    skipped = 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            skipped += 1
            continue
        if not isinstance(event, dict):
            skipped += 1
            continue
        events.append(redact(event))
    return events, skipped


def classify(event: dict) -> str | None:
    response = event.get("response") or {}
    status = response.get("status") if isinstance(response, dict) else None
    stack = event.get("stack")
    if stack or (isinstance(status, int) and status >= 500):
        return "exception"
    if isinstance(status, int) and 400 <= status < 500 and not stack:
        return "business"
    return None


def group_errors(service: str) -> list[dict]:
    events, skipped = load_events(service)
    groups: dict[str, dict] = {}
    for event in events:
        kind = classify(event)
        error_type = event.get("error_type")
        if not kind or not error_type:
            continue
        group = groups.setdefault(
            error_type,
            {
                "service": service,
                "error_type": error_type,
                "kind": kind,
                "count": 0,
                "first_seen": event.get("ts"),
                "last_seen": event.get("ts"),
                "sample": event,
            },
        )
        group["count"] += 1
        ts = event.get("ts")
        if ts and (group["first_seen"] is None or ts < group["first_seen"]):
            group["first_seen"] = ts
        if ts and (group["last_seen"] is None or ts > group["last_seen"]):
            group["last_seen"] = ts
    result = sorted(groups.values(), key=lambda item: item["error_type"])
    if skipped:
        result.append({"service": service, "skipped_malformed_lines": skipped})
    return result


def latest_lines(service: str, lines: int) -> list[dict]:
    events, _skipped = load_events(service)
    return events[-lines:]


def events_for(service: str, error_type: str) -> list[dict]:
    events, _skipped = load_events(service)
    return [event for event in events if event.get("error_type") == error_type and classify(event)]


def known_services() -> list[str]:
    if not logs_dir().exists():
        return []
    return sorted(path.stem for path in logs_dir().glob("*.jsonl"))


def valid_error_types(service: str) -> list[str]:
    try:
        groups = group_errors(service)
    except FileNotFoundError:
        return []
    return [item["error_type"] for item in groups if "error_type" in item]
