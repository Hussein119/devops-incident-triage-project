"""Open GitHub issues through the hosted GitHub MCP server, one fixed repo only."""

from __future__ import annotations

import json
import re
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient

from app.db import get_issue, incidents_for, save_issue
from app.logs import redact_text
from app.settings import config, repo_parts, secrets

ISSUE_URL = re.compile(r"https://github\.com/([^/]+)/([^/]+)/issues/(\d+)")
_force_dry_run = False


def set_force_dry_run(enabled: bool) -> None:
    global _force_dry_run
    _force_dry_run = enabled


def dry_run_enabled() -> bool:
    return _force_dry_run or config.github.dry_run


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
            }
        }
    )


async def list_mcp_tools() -> list[str]:
    tools = await _client().get_tools()
    return [tool.name for tool in tools]


def build_issue(service: str, error_type: str) -> dict:
    rows = incidents_for(service, error_type)
    if not rows:
        raise ValueError(f"{service} {error_type} is not saved yet. Save the incidents first.")
    first = rows[0]
    title = f"[{first['priority']}] {service}: {error_type} ({len(rows)} errors)"
    ids = ", ".join(row["correlation_id"] for row in rows)
    body = "\n".join(
        [
            f"Kind: {first['kind']}",
            f"First seen: {min(row['occurred_at'] for row in rows)}",
            f"Last seen: {max(row['occurred_at'] for row in rows)}",
            f"Correlation IDs: {ids}",
            f"Suggested solution: {first['solution']}",
            f"Runbook: {first['runbook'] or 'none'}",
            "",
            "Redacted request:",
            "```json",
            first["request_json"],
            "```",
            "",
            "Redacted response:",
            "```json",
            first["response_json"],
            "```",
        ]
    )
    return {"title": redact_text(title), "body": redact_text(body), "priority": first["priority"]}


def _extract_issue(payload: Any, owner: str, repo: str) -> tuple[int, str] | None:
    text = payload if isinstance(payload, str) else json.dumps(payload, default=str)
    match = ISSUE_URL.search(text)
    if not match:
        return None
    if match.group(1) != owner or match.group(2) != repo:
        return None
    return int(match.group(3)), match.group(0)


async def open_one(service: str, error_type: str) -> dict:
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
        issue = build_issue(service, error_type)
    except ValueError as exc:
        return {"service": service, "error_type": error_type, "status": "error", "error": str(exc)}

    if dry_run_enabled():
        return {
            "service": service,
            "error_type": error_type,
            "status": "dry_run",
            "title": issue["title"],
            "body": issue["body"],
        }

    if secrets.github_repo_url is None:
        return {"service": service, "error_type": error_type, "status": "error", "error": "GITHUB_REPO_URL is missing"}
    owner, repo = repo_parts(secrets.github_repo_url)
    try:
        tools = await _client().get_tools()
        tool = next((item for item in tools if item.name == "issue_write"), None)
        if tool is None:
            return {"service": service, "error_type": error_type, "status": "error", "error": "issue_write is not available"}
        result = await tool.ainvoke(
            {
                "method": "create",
                "owner": owner,
                "repo": repo,
                "title": issue["title"],
                "body": issue["body"],
            }
        )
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
        results.append(await open_one(service, error_type))
    return results
