"""Decide whether evals must run before the server starts."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from app.settings import ROOT, secrets
from app.models import PRIMARY_PROVIDER

STATE_PATH = ROOT / ".evals_state.json"

RELATED = [
    "config.json",
    "app/agent.py",
    "app/tools.py",
    "app/logs.py",
    "app/db.py",
    "app/github_mcp.py",
    "app/models.py",
    "app/settings.py",
    "app/knowledge.py",
    "app/pipeline.py",
    "app/simulator.py",
    "start_logs.py",
    "data/services.json",
    "uv.lock",
]


def related_files() -> list[Path]:
    files = [ROOT / name for name in RELATED]
    files.extend(sorted((ROOT / "data" / "policies").glob("*")))
    files.extend(sorted((ROOT / "scripts").glob("*")))
    files.extend(sorted((ROOT / "logsim").glob("*")))
    files.extend(sorted((ROOT / "evals").glob("*.py")))
    return [path for path in files if path.is_file()]


def fingerprint() -> str:
    digest = hashlib.sha256()
    for path in related_files():
        digest.update(path.relative_to(ROOT).as_posix().encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()


def load_state() -> dict | None:
    if not STATE_PATH.exists():
        return None
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def save_state(summary: dict, digest: str) -> None:
    payload = {
        "hash": digest,
        "scores": summary.get("scores"),
        "passed": summary.get("passed"),
        "provider": summary.get("provider"),
        "finished": not summary.get("skipped"),
        "skipped": summary.get("skipped", False),
        "time": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "experiment": summary.get("experiment"),
    }
    STATE_PATH.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def needs_run(force: bool = False) -> tuple[bool, str]:
    if secrets.langsmith_api_key is None:
        return False, "No LangSmith key. Skipping evals."
    if force:
        return True, "Forced eval run."
    state = load_state()
    digest = fingerprint()
    if state is None:
        return True, "First start. Running evals."
    if not state.get("finished"):
        return True, "The last eval run did not finish."
    if state.get("hash") != digest:
        return True, "A related file changed. Running evals."
    if state.get("provider") == "ollama" and PRIMARY_PROVIDER == "openrouter":
        return True, "The last evals used Ollama and OpenRouter is available again."
    return False, "No related file changed. Skipping evals."
