"""SQLite storage for incidents and GitHub issue links."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app.logs import events_for, redact, redact_text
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
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def save_findings(findings: list[dict]) -> dict:
    saved = []
    unsaved = []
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
                unsaved.append({"service": service, "error_type": error_type, "error": f"unknown service {service}"})
                continue
            if not events:
                unsaved.append({"service": service, "error_type": error_type, "error": "no matching log events"})
                continue
            for event in events:
                kind = "exception" if event.get("stack") or ((event.get("response") or {}).get("status") or 0) >= 500 else "business"
                conn.execute(
                    """
                    INSERT INTO incidents (
                      correlation_id, service, kind, error_type, message,
                      request_json, response_json, solution, priority, runbook,
                      occurred_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(correlation_id, service, error_type) DO UPDATE SET
                      kind=excluded.kind,
                      message=excluded.message,
                      request_json=excluded.request_json,
                      response_json=excluded.response_json,
                      solution=excluded.solution,
                      priority=excluded.priority,
                      runbook=excluded.runbook,
                      occurred_at=excluded.occurred_at,
                      updated_at=excluded.updated_at
                    """,
                    (
                        event.get("correlation_id"),
                        service,
                        kind,
                        error_type,
                        redact_text(str(event.get("message", ""))),
                        json.dumps(redact(event.get("request") or {}), ensure_ascii=False),
                        json.dumps(redact(event.get("response") or {}), ensure_ascii=False),
                        solution,
                        priority,
                        runbook,
                        event.get("ts") or _now(),
                        _now(),
                    ),
                )
                saved.append(
                    {
                        "correlation_id": event.get("correlation_id"),
                        "service": service,
                        "error_type": error_type,
                        "priority": priority,
                    }
                )
        conn.commit()
    return {"saved": len(saved), "rows": saved, "unsaved": unsaved}


def list_incidents(priority: str | None = None, service: str | None = None) -> list[dict]:
    query = "SELECT * FROM incidents WHERE 1=1"
    args: list[str] = []
    if priority:
        query += " AND priority = ?"
        args.append(priority)
    if service:
        query += " AND service = ?"
        args.append(service)
    query += " ORDER BY CASE priority WHEN 'high' THEN 0 WHEN 'mid' THEN 1 ELSE 2 END, service, correlation_id"
    with connect() as conn:
        return [dict(row) for row in conn.execute(query, args)]


def get_incident(correlation_id: str) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM incidents WHERE correlation_id = ? ORDER BY id LIMIT 1",
            (correlation_id,),
        ).fetchone()
    return dict(row) if row else None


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
