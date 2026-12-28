"""Watch the standalone backend log and run triage. Does not write logs."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from app.db import add_event
from app.logs import combined_log_path
from app.pipeline import set_status
from app.settings import config


def ensure_logs() -> None:
    path = combined_log_path()
    if path.exists():
        add_event("logs", f"Reading backend log {path.name}")
        set_status(last_log_tick=datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).replace(microsecond=0).isoformat())
    else:
        add_event("logs", "Waiting for start_logs.py to write data/logs/app.log")


async def watch_log_loop(stop: asyncio.Event) -> None:
    ensure_logs()
    path = combined_log_path()
    last_size = path.stat().st_size if path.exists() else -1
    interval = min(5, config.pipeline.log_interval_seconds)
    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            if stop.is_set():
                break
            if not path.exists():
                continue
            size = path.stat().st_size
            if size != last_size:
                stamp = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
                set_status(last_log_tick=stamp)
                add_event("logs", f"Backend log grew to {size} bytes")
                last_size = size


async def triage_loop(stop: asyncio.Event) -> None:
    from app.pipeline import triage_available

    interval = config.pipeline.triage_interval_seconds
    while not stop.is_set():
        try:
            if combined_log_path().exists():
                await triage_available()
        except Exception:
            pass
        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue
