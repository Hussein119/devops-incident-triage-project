from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    thread_id: str | None = None


class ChatResponse(BaseModel):
    thread_id: str
    status: str = "done"
    answer: str = ""
    approval: dict | None = None
    provider: str = "unknown"


class Decision(BaseModel):
    decision: Literal["approve", "reject"]
    message: str | None = None


class ApprovalRequest(BaseModel):
    decision: Literal["approve", "reject"] | None = None
    message: str | None = None
    decisions: list[Decision] | None = None

    @model_validator(mode="after")
    def require_a_decision(self):
        if not self.decisions and not self.decision:
            raise ValueError("Send decision or decisions")
        return self


class IncidentWrite(BaseModel):
    correlation_id: str | None = None
    service: str = "api"
    kind: Literal["exception", "business"] = "business"
    error_type: str = "Manual"
    message: str = ""
    request_json: Any = None
    response_json: Any = None
    solution: str = ""
    priority: Literal["high", "mid", "low"] = "low"
    runbook: str | None = None
    llm_response: str | None = None
    github_url: str | None = None
    occurred_at: str | None = None
