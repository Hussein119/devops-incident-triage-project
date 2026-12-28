from app.settings import config, resolve

import asyncio
import json
import os
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langchain.agents.middleware import PIIDetectionError
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from app.agent import build_agent
from app.db import (
    count_incidents,
    create_incident,
    delete_incident,
    get_incident,
    get_incident_by_id,
    list_events,
    list_incidents,
    list_issues,
    list_pages,
    update_incident,
)
from app.github_mcp import dry_run_enabled, dry_run_previews
from app.logs import contains_national_id, group_errors, known_services, paginate_events, redact, redact_text
from app.models import PRIMARY_PROVIDER, last_provider, provider_label
from app.pipeline import pipeline_status
from app.schemas import ApprovalRequest, ChatRequest, ChatResponse, IncidentWrite
from app.simulator import triage_loop, watch_log_loop

BLOCKED = "Please don't send national ID numbers in chat."


def _background_enabled() -> bool:
    if os.getenv("PYTEST_CURRENT_TEST"):
        return False
    if os.getenv("TRIAGE_BACKGROUND", "1") == "0":
        return False
    return bool(config.pipeline.background)


@asynccontextmanager
async def lifespan(app: FastAPI):
    stop = asyncio.Event()
    tasks: list[asyncio.Task] = []
    async with AsyncSqliteSaver.from_conn_string(str(resolve(config.paths.checkpoints_db))) as saver:
        app.state.agent = build_agent(checkpointer=saver)
        app.state.stop = stop
        if _background_enabled():
            tasks = [
                asyncio.create_task(watch_log_loop(stop)),
                asyncio.create_task(triage_loop(stop)),
            ]
        yield
        stop.set()
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)


app = FastAPI(title="Incident triage", lifespan=lifespan)


def config_for(thread_id: str) -> dict:
    return {"configurable": {"thread_id": thread_id}}


def message_text(content) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("text"):
                parts.append(str(item["text"]))
        return "".join(parts)
    return str(content or "")


def provider_from(result: dict) -> str:
    for message in reversed(result.get("messages") or []):
        meta = getattr(message, "response_metadata", None) or {}
        name = meta.get("model_provider") or meta.get("ls_provider")
        if name:
            return str(name)
    return last_provider() or PRIMARY_PROVIDER


def to_response(result: dict, thread_id: str) -> ChatResponse:
    provider = provider_from(result)
    if "__interrupt__" in result:
        return ChatResponse(
            thread_id=thread_id,
            status="pending_approval",
            approval=result["__interrupt__"][0].value,
            provider=provider_label(provider),
        )
    answer = redact_text(message_text(result["messages"][-1].content))
    return ChatResponse(thread_id=thread_id, answer=answer, provider=provider_label(provider))


def reject_if_waiting_message(message: str) -> None:
    if contains_national_id(message):
        raise HTTPException(status_code=400, detail=BLOCKED)


async def reject_if_busy(thread_id: str) -> None:
    state = await app.state.agent.aget_state(config_for(thread_id))
    if state.interrupts:
        raise HTTPException(status_code=409, detail="This thread is waiting for approval")


STREAM_LOOKBACK = 160


def sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


class AnswerBuffer:
    """Hold a short tail so PII that spans tokens is redacted before it is shown."""

    def __init__(self) -> None:
        self.raw = ""
        self.sent = ""

    def push(self, delta: str, final: bool = False) -> str:
        self.raw += delta
        redacted = redact_text(self.raw)
        visible = redacted if final else (redacted[:-STREAM_LOOKBACK] if len(redacted) > STREAM_LOOKBACK else "")
        piece = visible[len(self.sent) :] if visible.startswith(self.sent) else visible
        self.sent = visible
        if final:
            self.raw = ""
            self.sent = ""
        return piece


def unpack_stream(item):
    if isinstance(item, tuple) and len(item) == 3:
        return item[1], item[2]
    if isinstance(item, tuple) and len(item) == 2:
        first, second = item
        if isinstance(first, (tuple, list)) and isinstance(second, tuple) and len(second) == 2:
            return second
        return first, second
    return None, item


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "provider": provider_label(PRIMARY_PROVIDER),
        "dry_run": dry_run_enabled(),
        "pipeline": pipeline_status(),
        "log_interval_seconds": config.pipeline.log_interval_seconds,
    }


@app.get("/pipeline")
async def pipeline():
    return _pipeline_payload()


def _service_snapshot() -> list[dict]:
    from app.tools import RUNTIME

    rows = []
    for name, info in RUNTIME.items():
        public = {key: value for key, value in info.items() if key != "logs"}
        rows.append({"name": name, **public})
    return rows


def _error_groups(service: str | None = None) -> list[dict]:
    names = [service] if service else (known_services() or ["api", "payments", "worker"])
    groups: list[dict] = []
    for name in names:
        try:
            groups.extend(item for item in group_errors(name) if item.get("error_type"))
        except FileNotFoundError:
            continue
    return groups


def _issues_payload() -> dict:
    issues = list_issues()
    if dry_run_enabled():
        previews = [
            {
                "service": item["service"],
                "error_type": item["error_type"],
                "issue_url": "",
                "title": item.get("title") or f"{item['service']} {item['error_type']}",
                "status": "dry_run",
                "not_sent": True,
            }
            for item in dry_run_previews()
        ]
        if previews:
            issues = previews
    return {"dry_run": dry_run_enabled(), "issues": issues}


def _pipeline_payload() -> dict:
    return {
        "status": pipeline_status(),
        "events": list_events(),
        "pages": list_pages(),
        "interval_seconds": config.pipeline.log_interval_seconds,
        "page_size": config.pipeline.page_size,
    }


@app.get("/services")
async def services():
    return {"services": _service_snapshot()}


@app.get("/errors")
async def errors(service: str | None = None):
    if service and service not in known_services() and service not in {"api", "payments", "worker"}:
        raise HTTPException(status_code=404, detail="Unknown service")
    return {"groups": _error_groups(service)}


@app.get("/overview")
async def overview():
    issues = _issues_payload()
    return {
        "provider": provider_label(PRIMARY_PROVIDER),
        "dry_run": dry_run_enabled(),
        "pipeline": _pipeline_payload(),
        "services": _service_snapshot(),
        "errors": _error_groups(),
        "issues": issues["issues"],
        "incidents": {
            "total": count_incidents(),
            "high": count_incidents("high"),
            "mid": count_incidents("mid"),
            "low": count_incidents("low"),
        },
        "log_interval_seconds": config.pipeline.log_interval_seconds,
    }


@app.get("/pipeline/stream")
async def pipeline_stream():
    async def events():
        last = ""
        while True:
            payload = json.dumps(await overview(), ensure_ascii=False)
            if payload != last:
                yield f"data: {payload}\n\n"
                last = payload
            await asyncio.sleep(1)

    return StreamingResponse(events(), media_type="text/event-stream")


@app.get("/logs")
async def logs_preview(service: str = "api", page: int = 1, page_size: int | None = None):
    if service not in known_services() and service not in {"api", "payments", "worker"}:
        raise HTTPException(status_code=404, detail="Unknown service")
    size = page_size or config.pipeline.page_size
    try:
        if page == -1:
            first = paginate_events(service, page=1, page_size=size)
            page = first["pages"]
        payload = paginate_events(service, page=page, page_size=size)
    except FileNotFoundError:
        return {"service": service, "page": 1 if page < 1 else page, "events": [], "total": 0, "pages": 1}
    payload["events"] = [
        {
            "ts": event.get("ts"),
            "level": event.get("level"),
            "correlation_id": event.get("correlation_id"),
            "error_type": event.get("error_type"),
            "message": event.get("message"),
            "raw": event.get("raw"),
            "stack": event.get("stack"),
        }
        for event in payload["events"]
    ]
    return payload


@app.post("/chat", response_model=ChatResponse)
async def chat(req: ChatRequest) -> ChatResponse:
    reject_if_waiting_message(req.message)
    thread_id = req.thread_id or str(uuid4())
    await reject_if_busy(thread_id)
    inputs = {"messages": [{"role": "user", "content": req.message}]}
    try:
        result = await app.state.agent.ainvoke(inputs, config_for(thread_id))
    except PIIDetectionError:
        raise HTTPException(status_code=400, detail=BLOCKED)
    return to_response(result, thread_id)


@app.post("/threads")
async def create_thread():
    return {"thread_id": str(uuid4())}


@app.get("/threads/{thread_id}")
async def get_thread(thread_id: str):
    state = await app.state.agent.aget_state(config_for(thread_id))
    messages = state.values.get("messages", [])
    return {
        "thread_id": thread_id,
        "waiting_for_approval": bool(state.interrupts),
        "messages": [{"role": m.type, "content": redact_text(message_text(m.content))} for m in messages],
    }


@app.post("/chat/stream")
async def chat_stream(req: ChatRequest):
    reject_if_waiting_message(req.message)
    thread_id = req.thread_id or str(uuid4())
    await reject_if_busy(thread_id)

    async def events():
        paused = False
        answers = AnswerBuffer()
        yield sse("thread", {"thread_id": thread_id, "provider": provider_label(PRIMARY_PROVIDER)})
        inputs = {"messages": [{"role": "user", "content": req.message}]}
        try:
            async for item in app.state.agent.astream(
                inputs,
                config_for(thread_id),
                stream_mode=["messages", "updates"],
                subgraphs=True,
            ):
                mode, chunk = unpack_stream(item)
                async for event in _events_from_chunk(mode, chunk, answers):
                    if event.startswith("event: approval"):
                        paused = True
                    yield event
        except PIIDetectionError:
            yield sse("error", BLOCKED)
        except Exception:
            yield sse("error", "The agent failed. Try again.")
        leftover = answers.push("", final=True)
        if leftover:
            yield sse("answer", {"text": leftover, "provider": provider_label(last_provider() or PRIMARY_PROVIDER)})
        yield sse("end", {"thread_id": thread_id, "status": "paused" if paused else "finished"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _events_from_chunk(mode, chunk, answers: AnswerBuffer):
    if mode == "messages":
        token, metadata = chunk
        node = (metadata or {}).get("langgraph_node")
        text = message_text(getattr(token, "content", ""))
        tool_calls = getattr(token, "tool_calls", None) or []
        if node == "model" and text and not tool_calls:
            piece = answers.push(text)
            if piece:
                yield sse("answer", {"text": piece, "provider": provider_label(last_provider() or PRIMARY_PROVIDER)})
        if tool_calls:
            leftover = answers.push("", final=True)
            if leftover:
                yield sse("answer", {"text": leftover, "provider": provider_label(last_provider() or PRIMARY_PROVIDER)})
        for call in tool_calls:
            yield sse(
                "tool_requested",
                {"name": call.get("name"), "args": redact(call.get("args") or {})},
            )
    elif isinstance(chunk, dict) and "__interrupt__" in chunk:
        leftover = answers.push("", final=True)
        if leftover:
            yield sse("answer", {"text": leftover, "provider": provider_label(last_provider() or PRIMARY_PROVIDER)})
        yield sse("approval", chunk["__interrupt__"][0].value)
    elif isinstance(chunk, dict) and "tools" in chunk:
        leftover = answers.push("", final=True)
        if leftover:
            yield sse("answer", {"text": leftover, "provider": provider_label(last_provider() or PRIMARY_PROVIDER)})
        for msg in chunk["tools"].get("messages", []):
            content = redact_text(message_text(getattr(msg, "content", "")))
            yield sse(
                "tool_finished",
                {
                    "name": getattr(msg, "name", "tool"),
                    "ok": getattr(msg, "status", "success") != "error",
                    "result": content[:400],
                },
            )


CLIENT_DIST = resolve("client/dist")


@app.get("/")
async def home():
    index = CLIENT_DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    return HTMLResponse(
        "<!doctype html><html lang='en'><head><meta charset='utf-8'>"
        "<title>Incident triage</title></head><body>"
        "<h1>Incident triage</h1>"
        "<p>Build the React client first: cd client &amp;&amp; npm install &amp;&amp; npm run build</p>"
        "</body></html>",
        status_code=503,
    )


@app.get("/incidents")
async def incidents(
    priority: str | None = None,
    service: str | None = None,
    q: str | None = None,
    limit: int = 20,
    offset: int = 0,
):
    rows = list_incidents(priority, service, limit=limit, offset=offset, query_text=q)
    return {
        "items": rows,
        "total": count_incidents(priority, service, query_text=q),
        "limit": limit,
        "offset": offset,
    }


@app.get("/incidents/id/{incident_id}")
async def incident_by_id(incident_id: int):
    row = get_incident_by_id(incident_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No incident with that id")
    return row


@app.get("/incidents/{correlation_id}")
async def incident(correlation_id: str):
    row = get_incident(correlation_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No incident with that correlation ID")
    return row


@app.post("/incidents")
async def create_incident_route(body: IncidentWrite):
    return create_incident(body.model_dump())


@app.put("/incidents/id/{incident_id}")
async def update_incident_route(incident_id: int, body: IncidentWrite):
    row = update_incident(incident_id, body.model_dump(exclude_unset=True))
    if row is None:
        raise HTTPException(status_code=404, detail="No incident with that id")
    return row


@app.delete("/incidents/id/{incident_id}")
async def delete_incident_route(incident_id: int):
    if not delete_incident(incident_id):
        raise HTTPException(status_code=404, detail="No incident with that id")
    return {"deleted": True, "id": incident_id}


@app.get("/github-issues")
async def github_issues():
    return _issues_payload()


def _decisions_for(body: ApprovalRequest, actions: list) -> list[dict]:
    if body.decisions:
        if len(body.decisions) != len(actions):
            raise HTTPException(status_code=400, detail="Send one decision per waiting action")
        chosen = body.decisions
    elif len(actions) == 1 and body.decision:
        chosen = [type("D", (), {"decision": body.decision, "message": body.message})()]
    else:
        raise HTTPException(status_code=400, detail="Send one decision per waiting action")
    decisions = []
    for item in chosen:
        if item.decision == "reject":
            decisions.append({"type": "reject", "message": item.message or "A reviewer rejected this action."})
        else:
            decisions.append({"type": "approve"})
    return decisions


@app.post("/threads/{thread_id}/approval", response_model=ChatResponse)
async def decide(thread_id: str, body: ApprovalRequest) -> ChatResponse:
    state = await app.state.agent.aget_state(config_for(thread_id))
    if not state.interrupts:
        raise HTTPException(status_code=409, detail="Nothing is waiting for approval in this thread")
    actions = state.interrupts[0].value["action_requests"]
    result = await app.state.agent.ainvoke(
        Command(resume={"decisions": _decisions_for(body, actions)}),
        config_for(thread_id),
    )
    return to_response(result, thread_id)


@app.post("/threads/{thread_id}/approval/stream")
async def decide_stream(thread_id: str, body: ApprovalRequest):
    state = await app.state.agent.aget_state(config_for(thread_id))
    if not state.interrupts:
        raise HTTPException(status_code=409, detail="Nothing is waiting for approval in this thread")
    actions = state.interrupts[0].value["action_requests"]
    decisions = _decisions_for(body, actions)

    async def events():
        paused = False
        answers = AnswerBuffer()
        try:
            async for item in app.state.agent.astream(
                Command(resume={"decisions": decisions}),
                config_for(thread_id),
                stream_mode=["messages", "updates"],
                subgraphs=True,
            ):
                mode, chunk = unpack_stream(item)
                async for event in _events_from_chunk(mode, chunk, answers):
                    if event.startswith("event: approval"):
                        paused = True
                    yield event
        except Exception:
            yield sse("error", "The agent failed. Try again.")
        leftover = answers.push("", final=True)
        if leftover:
            yield sse("answer", {"text": leftover, "provider": provider_label(last_provider() or PRIMARY_PROVIDER)})
        yield sse("end", {"thread_id": thread_id, "status": "paused" if paused else "finished"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


if CLIENT_DIST.exists():
    app.mount("/", StaticFiles(directory=str(CLIENT_DIST), html=True), name="client")
