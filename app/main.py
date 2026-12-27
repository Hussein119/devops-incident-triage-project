from app.settings import config, resolve

import json
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, StreamingResponse
from langchain.agents.middleware import PIIDetectionError
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.types import Command

from app.agent import build_agent
from app.db import get_incident, list_incidents, list_issues
from app.github_mcp import dry_run_enabled, dry_run_previews
from app.logs import contains_national_id, redact, redact_text
from app.models import PRIMARY_PROVIDER, last_provider, provider_label
from app.schemas import ApprovalRequest, ChatRequest, ChatResponse

BLOCKED = "Please don't send national ID numbers in chat."


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with AsyncSqliteSaver.from_conn_string(str(resolve(config.paths.checkpoints_db))) as saver:
        app.state.agent = build_agent(checkpointer=saver)
        yield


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


def sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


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
    }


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
                async for event in _events_from_chunk(mode, chunk):
                    if event.startswith("event: approval"):
                        paused = True
                    yield event
        except PIIDetectionError:
            yield sse("error", BLOCKED)
        except Exception:
            yield sse("error", "The agent failed. Try again.")
        yield sse("end", {"thread_id": thread_id, "status": "paused" if paused else "finished"})

    return StreamingResponse(events(), media_type="text/event-stream")


async def _events_from_chunk(mode, chunk):
    if mode == "messages":
        token, metadata = chunk
        node = (metadata or {}).get("langgraph_node")
        text = message_text(getattr(token, "content", ""))
        if node == "model" and text and not getattr(token, "tool_calls", None):
            yield sse("answer", {"text": redact_text(text), "provider": provider_label(last_provider() or PRIMARY_PROVIDER)})
        for call in getattr(token, "tool_calls", None) or []:
            yield sse(
                "tool_requested",
                {"name": call.get("name"), "args": redact(call.get("args") or {})},
            )
    elif isinstance(chunk, dict) and "__interrupt__" in chunk:
        yield sse("approval", chunk["__interrupt__"][0].value)
    elif isinstance(chunk, dict) and "tools" in chunk:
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


@app.get("/")
async def home():
    return FileResponse(resolve("static/index.html"))


@app.get("/incidents")
async def incidents(priority: str | None = None, service: str | None = None):
    return list_incidents(priority, service)


@app.get("/incidents/{correlation_id}")
async def incident(correlation_id: str):
    row = get_incident(correlation_id)
    if row is None:
        raise HTTPException(status_code=404, detail="No incident with that correlation ID")
    return row


@app.get("/github-issues")
async def github_issues():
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
        try:
            async for item in app.state.agent.astream(
                Command(resume={"decisions": decisions}),
                config_for(thread_id),
                stream_mode=["messages", "updates"],
                subgraphs=True,
            ):
                mode, chunk = unpack_stream(item)
                async for event in _events_from_chunk(mode, chunk):
                    if event.startswith("event: approval"):
                        paused = True
                    yield event
        except Exception:
            yield sse("error", "The agent failed. Try again.")
        yield sse("end", {"thread_id": thread_id, "status": "paused" if paused else "finished"})

    return StreamingResponse(events(), media_type="text/event-stream")
