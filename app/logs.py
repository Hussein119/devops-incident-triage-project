"""Parse, redact, classify and group Spring Boot service logs.

Raw files are opened only here. HTTP APIs never read the log files.
"""

from __future__ import annotations

import json
import re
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

LINE_RE = re.compile(
    r"^(?P<ts>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}[+-]\d{2}:\d{2})\s+"
    r"(?P<level>TRACE|DEBUG|INFO|WARN|ERROR|FATAL)\s+"
    r"(?P<pid>\d+)\s+---\s+"
    r"\[(?P<app>[^\]]+)\]\s+"
    r"\[\s*(?P<thread>[^\]]+?)\s*\]\s+"
    r"(?P<logger>\S+)\s+:\s+"
    r"(?P<message>.*)$"
)
CORR_RE = re.compile(r"correlationId=(?P<value>[\w-]+)")
STATUS_RE = re.compile(r"status=(?P<value>\d{3})")
PATH_RE = re.compile(r"path=(?P<value>\S+)")
METHOD_RE = re.compile(r"method=(?P<value>[A-Z]+)")
DURATION_RE = re.compile(r"durationMs=(?P<value>\d+)")
USER_RE = re.compile(r"userId=(?P<value>\d+)")
ORDER_RE = re.compile(r"orderId=(?P<value>\d+)")
REQUEST_BODY_RE = re.compile(r"requestBody=(?P<value>\{.*\})(?:\s+name=|$)")
RESPONSE_BODY_RE = re.compile(r"responseBody=(?P<value>\{.*\})$")
HEADERS_RE = re.compile(r"headers=(?P<value>\{.*?\})\s+requestBody=")
SERVICE_NAMES = ["api", "payments", "worker"]
APP_TO_SERVICE = {
    "api-service": "api",
    "payments-service": "payments",
    "worker-service": "worker",
    "api": "api",
    "payments": "payments",
    "worker": "worker",
}

ERROR_PATTERNS: list[tuple[str, str, str]] = [
    (r"provider timeout|Payment gateway timeout|SocketTimeoutException|Read timed out", "ProviderTimeout", "exception"),
    (r"connection pool exhausted|CannotGetJdbcConnectionException", "ConnectionPoolExhausted", "exception"),
    (r"user_id|KeyError|NullPointerException", "KeyError", "exception"),
    (r"no space left|NoSpaceLeft|No space left on device", "NoSpaceLeft", "exception"),
    (r"card declined", "CardDeclined", "business"),
    (r"insufficient funds", "InsufficientFunds", "business"),
    (r"duplicate payment", "DuplicatePayment", "business"),
    (r"amount must be positive", "InvalidAmount", "business"),
    (r"order is not payable", "OrderNotPayable", "business"),
]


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
    text = re.sub(r"(?i)token=Bearer\s+\S+", "token=[REDACTED]", text)
    text = re.sub(r"(?i)(bearer\s+)\S+", r"\1[REDACTED]", text)
    text = re.sub(r"(?i)\b(token|password|authorization|cvv)=\S+", r"\1=[REDACTED]", text)
    text = re.sub(
        r"(?i)\bname=(?!\[REDACTED\])[^\s]+(?:\s+(?![A-Za-z_][\w]*=)[^\s=]+)?",
        "name=[REDACTED]",
        text,
    )
    text = re.sub(r'(?i)"(name|email|phone|nationalId|cardNumber|cvv|authorization)"\s*:\s*"[^"]*"', r'"\1":"[REDACTED]"', text)
    return text


def redact(value: Any) -> Any:
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            if str(key).lower() in SECRET_KEYS or str(key).lower() in {"email", "phone", "nationalid", "cardnumber"}:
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


def combined_log_path() -> Path:
    return logs_dir() / "app.log"


def log_path(service: str) -> Path:
    combined = combined_log_path()
    if combined.exists():
        return combined
    directory = logs_dir()
    for candidate in (directory / f"{service}.log", directory / f"{service}.jsonl"):
        if candidate.exists():
            return candidate
    return combined


def _extract(pattern: re.Pattern[str], text: str) -> str | None:
    match = pattern.search(text or "")
    return match.group("value") if match else None


def _json_field(pattern: re.Pattern[str], text: str) -> dict:
    match = pattern.search(text or "")
    if not match:
        return {}
    try:
        payload = json.loads(match.group("value"))
    except json.JSONDecodeError:
        return {}
    return payload if isinstance(payload, dict) else {}


def detect_error_type(text: str) -> str | None:
    for pattern, error_type, _kind in ERROR_PATTERNS:
        if re.search(pattern, text or "", flags=re.IGNORECASE):
            return error_type
    return None


def _is_stack_line(line: str) -> bool:
    stripped = line.lstrip()
    if not stripped:
        return False
    if LINE_RE.match(line):
        return False
    return (
        line.startswith("\t")
        or line.startswith(" ")
        or stripped.startswith("at ")
        or stripped.startswith("Caused by:")
        or stripped.startswith("...")
        or bool(re.match(r"^[\w.$]+(Exception|Error|Throwable)", stripped))
    )


def parse_log_text(text: str, service: str) -> tuple[list[dict], int]:
    events: list[dict] = []
    skipped = 0
    current: dict | None = None
    stack_lines: list[str] = []

    def flush() -> None:
        nonlocal current, stack_lines
        if current is None:
            return
        if stack_lines:
            current["stack"] = "\n".join(stack_lines)
        events.append(redact(current))
        current = None
        stack_lines = []

    for raw in text.splitlines():
        line = raw.rstrip("\n")
        if not line.strip():
            continue
        if line.startswith(" ") or "Spring Boot" in line or set(line) <= set("\\/ _.'`()|=-"):
            continue
        match = LINE_RE.match(line)
        if match:
            flush()
            message = match.group("message")
            blob = message
            app = match.group("app").strip()
            mapped = APP_TO_SERVICE.get(app, service)
            status = _extract(STATUS_RE, message)
            path = _extract(PATH_RE, message) or ""
            method = _extract(METHOD_RE, message) or ("POST" if path not in {"/health", ""} else "GET")
            request_body = _json_field(REQUEST_BODY_RE, message) or {
                "user_id": _extract(USER_RE, message),
                "order_id": _extract(ORDER_RE, message),
            }
            response_body = _json_field(RESPONSE_BODY_RE, message) or {"message": message}
            duration = _extract(DURATION_RE, message)
            current = {
                "ts": match.group("ts"),
                "service": mapped or service,
                "level": match.group("level"),
                "pid": int(match.group("pid")),
                "thread": match.group("thread").strip(),
                "logger": match.group("logger"),
                "correlation_id": _extract(CORR_RE, message),
                "error_type": detect_error_type(message),
                "message": message,
                "raw": line,
                "request": {
                    "method": method,
                    "path": path,
                    "headers": _json_field(HEADERS_RE, message),
                    "body": request_body,
                },
                "response": {
                    "status": int(status) if status and status != "000" else None,
                    "duration_ms": int(duration) if duration else None,
                    "body": response_body,
                },
            }
            continue
        if current is not None and _is_stack_line(line):
            stack_lines.append(line)
            current["error_type"] = current.get("error_type") or detect_error_type(line)
            continue
        skipped += 1
        flush()
    flush()
    for event in events:
        blob = f"{event.get('message', '')}\n{event.get('stack', '')}"
        event["error_type"] = event.get("error_type") or detect_error_type(blob)
        event["message"] = redact_text(str(event.get("message", "")))
        if event.get("stack"):
            event["stack"] = redact_text(str(event["stack"]))
        event["raw"] = redact_text(str(event.get("raw", "")))
    return events, skipped


def load_raw_lines(service: str) -> list[str]:
    path = log_path(service)
    if not path.exists():
        raise FileNotFoundError(f"No log file for service {service}")
    return path.read_text(encoding="utf-8").splitlines()


def load_events(service: str) -> tuple[list[dict], int]:
    path = log_path(service)
    if not path.exists():
        raise FileNotFoundError(f"No log file for service {service}")
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".jsonl":
        events, skipped = _load_jsonl(text)
    else:
        events, skipped = parse_log_text(text, service)
    if path.name == "app.log":
        events = [event for event in events if event.get("service") == service]
    return events, skipped


def _load_jsonl(text: str) -> tuple[list[dict], int]:
    events: list[dict] = []
    skipped = 0
    for line in text.splitlines():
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
    level = str(event.get("level") or "").upper()
    error_type = event.get("error_type")
    if stack or (isinstance(status, int) and status >= 500) or (level == "ERROR" and error_type):
        if error_type in {"CardDeclined", "InsufficientFunds", "DuplicatePayment", "InvalidAmount", "OrderNotPayable"}:
            return "business"
        return "exception"
    if error_type and error_type in {"CardDeclined", "InsufficientFunds", "DuplicatePayment", "InvalidAmount", "OrderNotPayable"}:
        return "business"
    if isinstance(status, int) and 400 <= status < 500 and not stack:
        return "business"
    if level == "WARN" and error_type:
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
                "message": event.get("message"),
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


def paginate_events(service: str, page: int = 1, page_size: int | None = None) -> dict:
    events, skipped = load_events(service)
    size = page_size or config.pipeline.page_size
    page = max(1, int(page))
    start = (page - 1) * size
    chunk = events[start : start + size]
    total = len(events)
    pages = max(1, (total + size - 1) // size) if total else 1
    return {
        "service": service,
        "page": page,
        "page_size": size,
        "total": total,
        "pages": pages,
        "skipped": skipped,
        "events": chunk,
    }


def page_from_offset(service: str, offset: int, page_size: int | None = None) -> dict:
    events, skipped = load_events(service)
    size = page_size or config.pipeline.page_size
    offset = max(0, int(offset))
    chunk = events[offset : offset + size]
    return {
        "service": service,
        "offset": offset,
        "page_size": size,
        "next_offset": offset + len(chunk),
        "total": len(events),
        "done": offset + len(chunk) >= len(events),
        "skipped": skipped,
        "events": chunk,
    }


def events_for(service: str, error_type: str) -> list[dict]:
    events, _skipped = load_events(service)
    return [event for event in events if event.get("error_type") == error_type and classify(event)]


def known_services() -> list[str]:
    if combined_log_path().exists():
        return list(SERVICE_NAMES)
    if not logs_dir().exists():
        return []
    names = {path.stem for path in logs_dir().glob("*.log") if path.stem in SERVICE_NAMES}
    names.update(path.stem for path in logs_dir().glob("*.jsonl") if path.stem in SERVICE_NAMES)
    return sorted(names)


def valid_error_types(service: str) -> list[str]:
    try:
        groups = group_errors(service)
    except FileNotFoundError:
        return []
    return [item["error_type"] for item in groups if "error_type" in item]


def render_page(events: list[dict]) -> str:
    lines = []
    for event in events:
        raw = event.get("raw") or event.get("message") or ""
        lines.append(str(raw))
        if event.get("stack"):
            lines.append(str(event["stack"]))
    return "\n".join(lines)
