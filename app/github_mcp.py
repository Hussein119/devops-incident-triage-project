"""Open GitHub issues through the hosted GitHub MCP server, one fixed repo only."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient

from app.db import get_issue, incidents_for, save_issue
from app.logs import classify, events_for, redact, redact_text
from app.settings import config, repo_parts, secrets

ISSUE_URL = re.compile(r"https://github\.com/([^/]+)/([^/]+)/issues/(\d+)")
_force_dry_run = False
_DRY_RUN_PREVIEWS: dict[tuple[str, str], dict] = {}


def set_force_dry_run(enabled: bool) -> None:
    global _force_dry_run
    _force_dry_run = enabled


def dry_run_enabled() -> bool:
    return _force_dry_run or config.github.dry_run


def dry_run_previews() -> list[dict]:
    return list(_DRY_RUN_PREVIEWS.values())


def _client() -> MultiServerMCPClient:
    if secrets.github_token is None:
        raise RuntimeError("GITHUB_TOKEN is missing")
    return MultiServerMCPClient(
        {
            "github": {
                "transport": "http",
                "url": config.github.mcp_url,
                "headers": {
                    "Authorization": f"Bearer {secrets.github_token.get_secret_value()}",
                    "X-MCP-Tools": "issue_write",
                },
                "timeout": config.github.timeout_seconds,
                "sse_read_timeout": config.github.timeout_seconds,
            }
        }
    )


async def list_mcp_tools() -> list[str]:
    tools = await asyncio.wait_for(_client().get_tools(), timeout=config.github.timeout_seconds)
    return [tool.name for tool in tools]


def _issue_from_rows(service: str, error_type: str, rows: list[dict], finding: dict | None = None) -> dict:
    first = rows[0]
    finding = finding or {}
    priority = finding.get("priority") or first.get("priority") or "high"
    solution = finding.get("solution") or first.get("solution") or ""
    runbook = finding.get("runbook") or first.get("runbook") or "none"
    kind = first.get("kind") or classify(first) or "exception"
    occurred = [row.get("occurred_at") or row.get("ts") or "" for row in rows]
    ids = ", ".join(str(row.get("correlation_id") or "") for row in rows)
    request = first.get("request_json")
    if request is None:
        request = json.dumps(redact(first.get("request") or {}), ensure_ascii=False)
    response = first.get("response_json")
    if response is None:
        response = json.dumps(redact(first.get("response") or {}), ensure_ascii=False)
    title = f"[{priority}] {service}: {error_type} ({len(rows)} errors)"
    body = "\n".join(
        [
            f"Kind: {kind}",
            f"First seen: {min(occurred) if occurred else ''}",
            f"Last seen: {max(occurred) if occurred else ''}",
            f"Correlation IDs: {ids}",
            f"Suggested solution: {solution}",
            f"Runbook: {runbook}",
            "",
            "Redacted request:",
            "```json",
            request if isinstance(request, str) else json.dumps(request, ensure_ascii=False),
            "```",
            "",
            "Redacted response:",
            "```json",
            response if isinstance(response, str) else json.dumps(response, ensure_ascii=False),
            "```",
        ]
    )
    return {"title": redact_text(title), "body": redact_text(body), "priority": priority}


def build_issue(service: str, error_type: str, finding: dict | None = None) -> dict:
    rows = incidents_for(service, error_type)
    if rows:
        return _issue_from_rows(service, error_type, rows, finding)
    events = events_for(service, error_type)
    if not events:
        raise ValueError(f"No log events for {service} {error_type}.")
    prepared = []
    for event in events:
        prepared.append(
            {
                **event,
                "kind": classify(event) or "exception",
                "occurred_at": event.get("ts"),
                "request_json": json.dumps(redact(event.get("request") or {}), ensure_ascii=False),
                "response_json": json.dumps(redact(event.get("response") or {}), ensure_ascii=False),
                "solution": (finding or {}).get("solution") or "",
                "priority": (finding or {}).get("priority") or "high",
                "runbook": (finding or {}).get("runbook"),
            }
        )
    return _issue_from_rows(service, error_type, prepared, finding)


def _extract_issue(payload: Any, owner: str, repo: str) -> tuple[int, str] | None:
    text = payload if isinstance(payload, str) else json.dumps(payload, default=str)
    match = ISSUE_URL.search(text)
    if not match:
        return None
    if match.group(1) != owner or match.group(2) != repo:
        return None
    return int(match.group(3)), match.group(0)


async def _create_remote_issue(owner: str, repo: str, title: str, body: str) -> Any:
    async def _call() -> Any:
        tools = await _client().get_tools()
        tool = next((item for item in tools if item.name == "issue_write"), None)
        if tool is None:
            raise RuntimeError("issue_write is not available")
        return await tool.ainvoke(
            {
                "method": "create",
                "owner": owner,
                "repo": repo,
                "title": title,
                "body": body,
            }
        )

    return await asyncio.wait_for(_call(), timeout=config.github.timeout_seconds)


async def open_one(service: str, error_type: str, finding: dict | None = None) -> dict:
    existing = get_issue(service, error_type)
    if existing:
        return {
            "service": service,
            "error_type": error_type,
            "status": "exists",
            "issue_url": existing["issue_url"],
            "issue_number": existing["issue_number"],
        }
    try:
        issue = build_issue(service, error_type, finding)
    except (ValueError, FileNotFoundError) as exc:
        return {"service": service, "error_type": error_type, "status": "error", "error": str(exc)}

    if dry_run_enabled():
        preview = {
            "service": service,
            "error_type": error_type,
            "status": "dry_run",
            "title": issue["title"],
            "body": issue["body"],
            "not_sent": True,
        }
        _DRY_RUN_PREVIEWS[(service, error_type)] = preview
        return preview

    if secrets.github_repo_url is None:
        return {"service": service, "error_type": error_type, "status": "error", "error": "GITHUB_REPO_URL is missing"}
    owner, repo = repo_parts(secrets.github_repo_url)
    try:
        result = await _create_remote_issue(owner, repo, issue["title"], issue["body"])
    except Exception as exc:  # noqa: BLE001 - report the failure, do not retry
        return {"service": service, "error_type": error_type, "status": "error", "error": f"GitHub request failed: {type(exc).__name__}"}

    parsed = _extract_issue(result, owner, repo)
    if parsed is None:
        return {
            "service": service,
            "error_type": error_type,
            "status": "error",
            "error": "GitHub did not return an issue link in the configured repo",
        }
    number, url = parsed
    save_issue(service, error_type, number, url)
    return {
        "service": service,
        "error_type": error_type,
        "status": "created",
        "issue_number": number,
        "issue_url": url,
    }


async def open_issues(errors: list[dict]) -> list[dict]:
    results = []
    seen = set()
    for item in errors:
        service = str(item.get("service", "")).strip()
        error_type = str(item.get("error_type", "")).strip()
        key = (service, error_type)
        if key in seen:
            continue
        seen.add(key)
        results.append(await open_one(service, error_type, item))
    return results
