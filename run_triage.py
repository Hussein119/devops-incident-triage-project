"""Triage current log pages without the UI. Reads log files directly."""

from app.settings import config as _config  # noqa: F401

import asyncio

from app.db import list_incidents, list_issues
from app.github_mcp import dry_run_enabled, dry_run_previews
from app.models import last_provider, provider_label
from app.pipeline import triage_available
from app.simulator import ensure_logs


async def main() -> None:
    ensure_logs()
    result = await triage_available()
    rows = list_incidents()
    print("provider:", provider_label(last_provider()))
    print("pages:", len(result["pages"]))
    print("llm_calls:", result["llm_calls"])
    print("incidents:", len(rows))
    if dry_run_enabled():
        print("github dry-run previews:", len(dry_run_previews()))
        for item in dry_run_previews():
            print(" not sent ", item.get("title"))
    else:
        for item in list_issues():
            print(" issue ", item.get("issue_url"))


if __name__ == "__main__":
    asyncio.run(main())
