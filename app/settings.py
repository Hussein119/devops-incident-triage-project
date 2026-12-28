"""Load config.json for static values and .env for secrets."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT / "config.json"
REPO_URL = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)/?$")


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OpenRouterConfig(StrictModel):
    model: str
    timeout_seconds: int = Field(gt=0)
    max_tokens: int = Field(gt=0)


class OllamaConfig(StrictModel):
    model: str
    timeout_seconds: int = Field(gt=0)
    port: int = Field(gt=0)


class ModelsConfig(StrictModel):
    primary: Literal["ollama", "openrouter"] = "ollama"
    openrouter: OpenRouterConfig
    ollama: OllamaConfig
    embedding: str
    min_relevance: float


class CallLimits(StrictModel):
    model_calls: int = Field(gt=0)
    tool_calls: int = Field(gt=0)


class LimitsConfig(StrictModel):
    main: CallLimits
    runbook_expert: CallLimits
    max_log_lines: int = Field(gt=0)
    page_size: int = Field(gt=0, default=20)


class PriorityConfig(StrictModel):
    disk_used_pct_high: int
    business_repeat_mid: int = Field(gt=0)


class PathsConfig(StrictModel):
    logs: str
    services: str
    policies: str
    incidents_db: str
    checkpoints_db: str


class GithubConfig(StrictModel):
    mcp_url: str
    timeout_seconds: int = Field(gt=0)
    dry_run: bool


class LangSmithConfig(StrictModel):
    tracing: bool
    project: str
    dataset: str


class ServerConfig(StrictModel):
    host: str
    port: int = Field(gt=0)


class PipelineConfig(StrictModel):
    log_interval_seconds: int = Field(gt=0, default=30)
    triage_interval_seconds: int = Field(gt=0, default=30)
    page_size: int = Field(gt=0, default=20)
    background: bool = True


class AppConfig(StrictModel):
    models: ModelsConfig
    limits: LimitsConfig
    priority: PriorityConfig
    paths: PathsConfig
    github: GithubConfig
    langsmith: LangSmithConfig
    server: ServerConfig
    pipeline: PipelineConfig = PipelineConfig()


class Secrets(StrictModel):
    openrouter_api_key: SecretStr | None = None
    langsmith_api_key: SecretStr | None = None
    github_token: SecretStr | None = None
    github_repo_url: str | None = None


def _secret(name: str) -> SecretStr | None:
    value = os.getenv(name, "").strip()
    return SecretStr(value) if value else None


def load_config(path: Path = CONFIG_PATH) -> AppConfig:
    try:
        raw: Any = json.loads(path.read_text(encoding="utf-8"))
        return AppConfig.model_validate(raw)
    except FileNotFoundError as exc:
        raise SystemExit(f"Missing config file: {path}") from exc
    except json.JSONDecodeError as exc:
        raise SystemExit(f"config.json is not valid JSON: {exc}") from exc
    except ValidationError as exc:
        raise SystemExit(f"config.json is invalid:\n{exc}") from exc


def load_secrets() -> Secrets:
    repo = os.getenv("GITHUB_REPO_URL", "").strip() or None
    if not repo or not REPO_URL.match(repo):
        raise SystemExit("GITHUB_REPO_URL must be a https://github.com/owner/repo link")
    return Secrets(
        openrouter_api_key=_secret("OPENROUTER_API_KEY"),
        langsmith_api_key=_secret("LANGSMITH_API_KEY"),
        github_token=_secret("GITHUB_TOKEN"),
        github_repo_url=repo,
    )


def apply_langsmith(config: AppConfig, secrets: Secrets) -> None:
    tracing = config.langsmith.tracing and secrets.langsmith_api_key is not None
    os.environ["LANGSMITH_TRACING"] = "true" if tracing else "false"
    os.environ["LANGSMITH_PROJECT"] = config.langsmith.project
    if secrets.langsmith_api_key is not None:
        os.environ["LANGSMITH_API_KEY"] = secrets.langsmith_api_key.get_secret_value()


def repo_parts(url: str) -> tuple[str, str]:
    match = REPO_URL.match(url)
    if not match:
        raise ValueError("GITHUB_REPO_URL must be a https://github.com/owner/repo link")
    return match.group(1), match.group(2)


def resolve(path: str) -> Path:
    candidate = Path(path)
    return candidate if candidate.is_absolute() else ROOT / candidate


load_dotenv(ROOT / ".env")
config = load_config()
secrets = load_secrets()
apply_langsmith(config, secrets)
