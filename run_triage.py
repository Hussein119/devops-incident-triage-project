"""Triage every service without the UI. Approvals are rejected because nobody is present."""

import asyncio
import uuid

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agent import build_agent
from app.db import list_incidents
from app.models import last_provider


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
    print("provider:", last_provider())
    print("incidents:", len(rows))
    print(result["messages"][-1].content)


if __name__ == "__main__":
    asyncio.run(main())
