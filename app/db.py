"""SQLite storage for incidents, GitHub issues, pagination cursors and pipeline events."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app.logs import classify, events_for, group_errors, known_services, redact, redact_text, valid_error_types
from app.settings import config, resolve

_db_path: Path | None = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents (
  id             INTEGER PRIMARY KEY,
  correlation_id TEXT NOT NULL,
  service        TEXT NOT NULL,
  kind           TEXT NOT NULL CHECK (kind IN ('exception', 'business')),
  error_type     TEXT NOT NULL,
  message        TEXT NOT NULL,
  request_json   TEXT NOT NULL,
  response_json  TEXT NOT NULL,
  solution       TEXT NOT NULL,
  priority       TEXT NOT NULL CHECK (priority IN ('high', 'mid', 'low')),
  runbook        TEXT,
  llm_response   TEXT,
  github_url     TEXT,
  occurred_at    TEXT NOT NULL,
  updated_at     TEXT NOT NULL,
  UNIQUE (correlation_id, service, error_type)
);
CREATE INDEX IF NOT EXISTS idx_incidents_priority ON incidents (priority, service);
CREATE TABLE IF NOT EXISTS github_issues (
  service      TEXT NOT NULL,
  error_type   TEXT NOT NULL,
  issue_number INTEGER NOT NULL,
  issue_url    TEXT NOT NULL,
  created_at   TEXT NOT NULL,
  PRIMARY KEY (service, error_type)
);
CREATE TABLE IF NOT EXISTS log_cursors (
  service     TEXT PRIMARY KEY,
  next_offset INTEGER NOT NULL,
  updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS triage_pages (
  id            INTEGER PRIMARY KEY,
  service       TEXT NOT NULL,
  page          INTEGER NOT NULL,
  offset_start  INTEGER NOT NULL,
  offset_end    INTEGER NOT NULL,
  llm_called    INTEGER NOT NULL,
  llm_response  TEXT,
  github_result TEXT,
  saved_rows    INTEGER NOT NULL,
  created_at    TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pipeline_events (
  id         INTEGER PRIMARY KEY,
  ts         TEXT NOT NULL,
  kind       TEXT NOT NULL,
  message    TEXT NOT NULL
);
"""


def set_db_path(path: str | Path | None) -> None:
    global _db_path
    _db_path = Path(path) if path else None


def db_path() -> Path:
    return _db_path or resolve(config.paths.incidents_db)


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    _ensure_columns(conn)
    return conn


def _ensure_columns(conn: sqlite3.Connection) -> None:
    columns = {row[1] for row in conn.execute("PRAGMA table_info(incidents)")}
    if "llm_response" not in columns:
        conn.execute("ALTER TABLE incidents ADD COLUMN llm_response TEXT")
    if "github_url" not in columns:
        conn.execute("ALTER TABLE incidents ADD COLUMN github_url TEXT")


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def add_event(kind: str, message: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO pipeline_events (ts, kind, message) VALUES (?, ?, ?)",
            (_now(), kind, redact_text(message)),
        )
        conn.commit()


def list_events(limit: int = 80) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM pipeline_events ORDER BY id DESC LIMIT ?",
            (max(1, limit),),
        ).fetchall()
    return [dict(row) for row in reversed(rows)]


def get_cursor(service: str) -> int:
    with connect() as conn:
        row = conn.execute("SELECT next_offset FROM log_cursors WHERE service = ?", (service,)).fetchone()
    return int(row["next_offset"]) if row else 0


def set_cursor(service: str, offset: int) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO log_cursors (service, next_offset, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(service) DO UPDATE SET
              next_offset=excluded.next_offset,
              updated_at=excluded.updated_at
            """,
            (service, int(offset), _now()),
        )
        conn.commit()


def save_page_record(payload: dict) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO triage_pages (
              service, page, offset_start, offset_end, llm_called,
              llm_response, github_result, saved_rows, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload["service"],
                payload["page"],
                payload["offset_start"],
                payload["offset_end"],
                1 if payload.get("llm_called") else 0,
                payload.get("llm_response"),
                json.dumps(payload.get("github_result") or [], ensure_ascii=False),
                payload.get("saved_rows") or 0,
                _now(),
            ),
        )
        conn.commit()


def list_pages(limit: int = 40) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM triage_pages ORDER BY id DESC LIMIT ?",
            (max(1, limit),),
        ).fetchall()
    return [dict(row) for row in rows]


def save_findings(findings: list[dict], llm_response: str | None = None, github_urls: dict | None = None) -> dict:
    saved = []
    unsaved = []
    github_urls = github_urls or {}
    with connect() as conn:
        for finding in findings:
            service = str(finding.get("service", "")).strip()
            error_type = str(finding.get("error_type", "")).strip()
            priority = str(finding.get("priority", "")).strip()
            solution = redact_text(str(finding.get("solution", "")).strip())
            runbook = finding.get("runbook") or None
            if runbook:
                runbook = redact_text(str(runbook))
            if priority not in {"high", "mid", "low"}:
                unsaved.append({"service": service, "error_type": error_type, "error": "priority must be high, mid or low"})
                continue
            try:
                events = events_for(service, error_type)
            except FileNotFoundError:
                known = ", ".join(known_services()) or "none"
                unsaved.append(
                    {
                        "service": service,
                        "error_type": error_type,
                        "error": f"unknown service {service}. Valid services: {known}",
                    }
                )
                continue
            if not events:
                valid = ", ".join(valid_error_types(service)) or "none"
                unsaved.append(
                    {
                        "service": service,
                        "error_type": error_type,
                        "error": f"unknown error_type {error_type}. Valid error types: {valid}",
                    }
                )
                continue
            issue_url = github_urls.get((service, error_type)) or finding.get("github_url")
            for event in events:
                if finding.get("correlation_ids") and event.get("correlation_id") not in finding["correlation_ids"]:
                    continue
                kind = classify(event) or "business"
                corr = event.get("correlation_id") or f"{service}-{error_type}-{event.get('ts')}"
                conn.execute(
                    """
                    INSERT INTO incidents (
                      correlation_id, service, kind, error_type, message,
                      request_json, response_json, solution, priority, runbook,
                      llm_response, github_url, occurred_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(correlation_id, service, error_type) DO UPDATE SET
                      kind=excluded.kind,
                      message=excluded.message,
                      request_json=excluded.request_json,
                      response_json=excluded.response_json,
                      solution=excluded.solution,
                      priority=excluded.priority,
                      runbook=excluded.runbook,
                      llm_response=excluded.llm_response,
                      github_url=excluded.github_url,
                      occurred_at=excluded.occurred_at,
                      updated_at=excluded.updated_at
                    """,
                    (
                        corr,
                        service,
                        kind,
                        error_type,
                        redact_text(str(event.get("message", ""))),
                        json.dumps(redact(event.get("request") or {}), ensure_ascii=False),
                        json.dumps(redact(event.get("response") or {}), ensure_ascii=False),
                        solution,
                        priority,
                        runbook,
                        redact_text(llm_response or finding.get("llm_response") or ""),
                        issue_url,
                        event.get("ts") or _now(),
                        _now(),
                    ),
                )
                saved.append(
                    {
                        "correlation_id": corr,
                        "service": service,
                        "error_type": error_type,
                        "priority": priority,
                    }
                )
        conn.commit()
    still_unsaved = []
    for service in known_services():
        try:
            groups = group_errors(service)
        except FileNotFoundError:
            continue
        for group in groups:
            error_type = group.get("error_type")
            if error_type and not incidents_for(service, error_type):
                still_unsaved.append({"service": service, "error_type": error_type})
    return {"saved": len(saved), "rows": saved, "unsaved": unsaved, "still_unsaved": still_unsaved}


def _incident_filters(
    priority: str | None = None,
    service: str | None = None,
    query_text: str | None = None,
) -> tuple[str, list]:
    clause = " WHERE 1=1"
    args: list = []
    if priority:
        clause += " AND priority = ?"
        args.append(priority)
    if service:
        clause += " AND service = ?"
        args.append(service)
    if query_text:
        like = f"%{query_text.strip()}%"
        clause += " AND (correlation_id LIKE ? OR error_type LIKE ? OR message LIKE ? OR solution LIKE ?)"
        args.extend([like, like, like, like])
    return clause, args


def list_incidents(
    priority: str | None = None,
    service: str | None = None,
    limit: int | None = None,
    offset: int = 0,
    query_text: str | None = None,
) -> list[dict]:
    clause, args = _incident_filters(priority, service, query_text)
    query = "SELECT * FROM incidents" + clause
    query += " ORDER BY CASE priority WHEN 'high' THEN 0 WHEN 'mid' THEN 1 ELSE 2 END, service, correlation_id"
    if limit is not None:
        query += " LIMIT ? OFFSET ?"
        args.extend([int(limit), int(offset)])
    with connect() as conn:
        return [dict(row) for row in conn.execute(query, args)]


def count_incidents(
    priority: str | None = None,
    service: str | None = None,
    query_text: str | None = None,
) -> int:
    clause, args = _incident_filters(priority, service, query_text)
    with connect() as conn:
        return int(conn.execute("SELECT COUNT(*) AS n FROM incidents" + clause, args).fetchone()["n"])


def get_incident(correlation_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM incidents WHERE correlation_id = ? ORDER BY id LIMIT 1",
            (correlation_id,),
        ).fetchone()
    return dict(row) if row else None


def get_incident_by_id(incident_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
    return dict(row) if row else None


def create_incident(payload: dict) -> dict:
    now = _now()
    with connect() as conn:
        cursor = conn.execute(
            """
            INSERT INTO incidents (
              correlation_id, service, kind, error_type, message,
              request_json, response_json, solution, priority, runbook,
              llm_response, github_url, occurred_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(payload.get("correlation_id") or f"manual-{now}"),
                str(payload.get("service") or "api"),
                str(payload.get("kind") or "business"),
                str(payload.get("error_type") or "Manual"),
                redact_text(str(payload.get("message") or "")),
                json.dumps(redact(payload.get("request") or payload.get("request_json") or {}), ensure_ascii=False)
                if not isinstance(payload.get("request_json"), str)
                else payload.get("request_json"),
                json.dumps(redact(payload.get("response") or payload.get("response_json") or {}), ensure_ascii=False)
                if not isinstance(payload.get("response_json"), str)
                else payload.get("response_json"),
                redact_text(str(payload.get("solution") or "")),
                str(payload.get("priority") or "low"),
                payload.get("runbook"),
                redact_text(str(payload.get("llm_response") or "")),
                payload.get("github_url"),
                payload.get("occurred_at") or now,
                now,
            ),
        )
        conn.commit()
        incident_id = cursor.lastrowid
    return get_incident_by_id(int(incident_id)) or {}


def update_incident(incident_id: int, payload: dict) -> dict | None:
    current = get_incident_by_id(incident_id)
    if current is None:
        return None
    fields = {
        "correlation_id": payload.get("correlation_id", current["correlation_id"]),
        "service": payload.get("service", current["service"]),
        "kind": payload.get("kind", current["kind"]),
        "error_type": payload.get("error_type", current["error_type"]),
        "message": redact_text(str(payload.get("message", current["message"]))),
        "request_json": payload.get("request_json", current["request_json"]),
        "response_json": payload.get("response_json", current["response_json"]),
        "solution": redact_text(str(payload.get("solution", current["solution"]))),
        "priority": payload.get("priority", current["priority"]),
        "runbook": payload.get("runbook", current["runbook"]),
        "llm_response": payload.get("llm_response", current.get("llm_response")),
        "github_url": payload.get("github_url", current.get("github_url")),
        "occurred_at": payload.get("occurred_at", current["occurred_at"]),
    }
    if not isinstance(fields["request_json"], str):
        fields["request_json"] = json.dumps(redact(fields["request_json"] or {}), ensure_ascii=False)
    if not isinstance(fields["response_json"], str):
        fields["response_json"] = json.dumps(redact(fields["response_json"] or {}), ensure_ascii=False)
    with connect() as conn:
        conn.execute(
            """
            UPDATE incidents SET
              correlation_id=?, service=?, kind=?, error_type=?, message=?,
              request_json=?, response_json=?, solution=?, priority=?, runbook=?,
              llm_response=?, github_url=?, occurred_at=?, updated_at=?
            WHERE id=?
            """,
            (
                fields["correlation_id"],
                fields["service"],
                fields["kind"],
                fields["error_type"],
                fields["message"],
                fields["request_json"],
                fields["response_json"],
                fields["solution"],
                fields["priority"],
                fields["runbook"],
                fields["llm_response"],
                fields["github_url"],
                fields["occurred_at"],
                _now(),
                incident_id,
            ),
        )
        conn.commit()
    return get_incident_by_id(incident_id)


def delete_incident(incident_id: int) -> bool:
    with connect() as conn:
        cursor = conn.execute("DELETE FROM incidents WHERE id = ?", (incident_id,))
        conn.commit()
        return cursor.rowcount > 0


def incidents_for(service: str, error_type: str) -> list[dict]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM incidents WHERE service = ? AND error_type = ? ORDER BY correlation_id",
            (service, error_type),
        ).fetchall()
    return [dict(row) for row in rows]


def get_issue(service: str, error_type: str) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM github_issues WHERE service = ? AND error_type = ?",
            (service, error_type),
        ).fetchone()
    return dict(row) if row else None


def save_issue(service: str, error_type: str, issue_number: int, issue_url: str) -> None:
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO github_issues (service, error_type, issue_number, issue_url, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(service, error_type) DO UPDATE SET
              issue_number=excluded.issue_number,
              issue_url=excluded.issue_url
            """,
            (service, error_type, issue_number, issue_url, _now()),
        )
        conn.commit()


def list_issues() -> list[dict]:
    with connect() as conn:
        return [dict(row) for row in conn.execute("SELECT * FROM github_issues ORDER BY service, error_type")]
