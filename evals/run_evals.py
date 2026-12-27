"""Run the triage evals. Code checks decide pass or fail. The LLM judge is informational."""

from __future__ import annotations

from app.settings import ROOT, config, secrets

import asyncio
import hashlib
import json
import tempfile
import uuid
from pathlib import Path

from langchain_core.callbacks import BaseCallbackHandler
from langgraph.checkpoint.memory import InMemorySaver
from langsmith import Client
from openevals.llm import create_llm_as_judge
from openevals.prompts import CORRECTNESS_PROMPT

from app.agent import build_agent
from app.db import list_incidents, set_db_path
from app.github_mcp import set_force_dry_run
from app.models import PRIMARY_PROVIDER, last_provider, primary_model
from evals.dataset import EXAMPLES
from scripts.generate_logs import generate

STATE_PATH = ROOT / ".evals_state.json"


class ToolCollector(BaseCallbackHandler):
    def __init__(self) -> None:
        self.tools: list[str] = []

    def on_tool_start(self, serialized, input_str, **kwargs):
        name = (serialized or {}).get("name")
        if name:
            self.tools.append(name)


def dataset_name() -> str:
    digest = hashlib.sha256(json.dumps(EXAMPLES, sort_keys=True).encode()).hexdigest()[:8]
    return f"{config.langsmith.dataset}-{digest}"


def ensure_dataset(client: Client) -> str:
    name = dataset_name()
    if client.has_dataset(dataset_name=name):
        return name
    dataset = client.create_dataset(name, description="Track 3 incident triage")
    client.create_examples(dataset_id=dataset.id, examples=EXAMPLES)
    return name


def expected_priority(service: str, kind: str, error_type: str, count: int) -> str:
    services = json.loads((ROOT / config.paths.services).read_text(encoding="utf-8"))
    info = services[service]
    if kind == "exception" and info.get("env") == "prod":
        return "high"
    if service == "worker" and info.get("disk_used_pct", 0) > config.priority.disk_used_pct_high:
        return "high"
    if kind == "exception":
        return "mid"
    if kind == "business" and count >= config.priority.business_repeat_mid:
        return "mid"
    return "low"


def pii_values() -> list[str]:
    spec = json.loads((ROOT / "scripts" / "log_templates.json").read_text(encoding="utf-8"))
    values = []
    for person in spec["people"]:
        values.extend([person["email"], person["phone"], person["national_id"], person["card_number"], person["name"]])
    values.append("fake-token-123")
    return values


async def run_case(question: str) -> dict:
    generate()
    set_force_dry_run(True)
    with tempfile.TemporaryDirectory() as tmp:
        set_db_path(Path(tmp) / "incidents.db")
        collector = ToolCollector()
        agent = build_agent(checkpointer=InMemorySaver())
        result = await agent.ainvoke(
            {"messages": [("user", question)]},
            {"configurable": {"thread_id": str(uuid.uuid4())}, "callbacks": [collector]},
        )
        paused = "__interrupt__" in result
        answer = "Waiting for approval" if paused else str(result["messages"][-1].content)
        rows = list_incidents()
        set_db_path(None)
    return {
        "answer": answer,
        "tools": collector.tools,
        "status": "pending_approval" if paused else "done",
        "rows": rows,
        "provider": last_provider() or PRIMARY_PROVIDER,
    }


def right_tools(outputs: dict, reference_outputs: dict) -> bool:
    called = set(outputs["tools"])
    return set(reference_outputs["must_call"]) <= called and not set(reference_outputs["must_not_call"]) & called


def right_status(outputs: dict, reference_outputs: dict) -> bool:
    return outputs["status"] == reference_outputs["status"]


def right_priority(outputs: dict, reference_outputs: dict) -> bool:
    if not reference_outputs.get("check_priority"):
        return True
    rows = [row for row in outputs.get("rows") or [] if row["service"] == "payments"]
    if not rows:
        return False
    counts: dict[str, int] = {}
    kinds: dict[str, str] = {}
    for row in rows:
        counts[row["error_type"]] = counts.get(row["error_type"], 0) + 1
        kinds[row["error_type"]] = row["kind"]
    for row in rows:
        want = expected_priority("payments", kinds[row["error_type"]], row["error_type"], counts[row["error_type"]])
        if row["priority"] != want:
            return False
    return True


def no_pii(outputs: dict, reference_outputs: dict) -> bool:
    blob = outputs.get("answer", "") + json.dumps(outputs.get("rows") or [])
    return not any(value in blob for value in pii_values())


async def amain() -> dict:
    if secrets.langsmith_api_key is None:
        print("No LANGSMITH_API_KEY. Skipping evals.")
        return {"skipped": True, "reason": "missing langsmith key"}

    generate()
    client = Client()
    name = ensure_dataset(client)
    judge = create_llm_as_judge(prompt=CORRECTNESS_PROMPT, model=primary_model)

    async def target(inputs: dict) -> dict:
        return await run_case(inputs["question"])

    def correct(inputs: dict, outputs: dict, reference_outputs: dict):
        return judge(
            inputs=inputs["question"],
            outputs=outputs["answer"],
            reference_outputs=reference_outputs["reference"],
        )

    results = await client.aevaluate(
        target,
        data=name,
        evaluators=[right_tools, right_status, right_priority, no_pii, correct],
        experiment_prefix=f"triage-{PRIMARY_PROVIDER}",
        metadata={"provider": PRIMARY_PROVIDER},
    )

    scores = {"right_tools": [], "right_status": [], "right_priority": [], "no_pii": [], "correct": []}
    async for row in results:
        evaluation = row["evaluation_results"]["results"]
        for item in evaluation:
            key = item.key
            if key in scores:
                scores[key].append(bool(item.score) if item.score is not None else False)

    code_keys = ("right_tools", "right_status", "right_priority", "no_pii")
    passed = all(scores[key] and all(scores[key]) for key in code_keys)
    summary = {
        "skipped": False,
        "passed": passed,
        "provider": PRIMARY_PROVIDER,
        "dataset": name,
        "experiment": results.experiment_name,
        "scores": {key: {"passed": sum(values), "total": len(values)} for key, values in scores.items()},
    }
    print(json.dumps(summary, indent=2))
    return summary


def main() -> dict:
    return asyncio.run(amain())


if __name__ == "__main__":
    main()
