"""Triage every service without the UI. Approvals are rejected because nobody is present."""

from app.settings import config as _config  # noqa: F401

import asyncio
import uuid

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agent import build_agent
from app.db import list_incidents, list_issues
from app.github_mcp import dry_run_enabled, dry_run_previews
from app.models import last_provider, provider_label


PROMPT = (
    "Triage api, payments and worker. Save every exception and business error, "
    "then open GitHub issues for the high priority errors. Do not scale or restart anything."
)


async def main() -> None:
    agent = build_agent(checkpointer=InMemorySaver())
    config = {"configurable": {"thread_id": str(uuid.uuid4())}}
    result = await agent.ainvoke({"messages": [("user", PROMPT)]}, config)
    while "__interrupt__" in result:
        actions = result["__interrupt__"][0].value["action_requests"]
        decisions = [{"type": "reject", "message": "No reviewer is present in run_triage.py."} for _ in actions]
        result = await agent.ainvoke(Command(resume={"decisions": decisions}), config)
    rows = list_incidents()
    print("provider:", provider_label(last_provider()))
    print("incidents:", len(rows))
    if dry_run_enabled():
        print("github dry-run previews:", len(dry_run_previews()))
        for item in dry_run_previews():
            print(" not sent ", item.get("title"))
    else:
        for item in list_issues():
            print(" issue ", item.get("issue_url"))
    print(result["messages"][-1].content)


if __name__ == "__main__":
    asyncio.run(main())
