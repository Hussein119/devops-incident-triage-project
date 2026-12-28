"""Chat model selection. Ollama is the default; OpenRouter is optional. Embeddings always use Ollama."""

from __future__ import annotations

import logging
import os
import socket
from pathlib import Path

from app.settings import config, secrets

from langchain.chat_models import init_chat_model

log = logging.getLogger(__name__)

_last_provider = "unknown"


def last_provider() -> str:
    return _last_provider


def set_last_provider(name: str) -> None:
    global _last_provider
    _last_provider = name


def note_provider(name: str | None) -> str:
    """Record which provider answered and write it to the log."""
    value = (name or PRIMARY_PROVIDER or "unknown").strip().lower()
    if "ollama" in value:
        value = "ollama"
    elif "openrouter" in value:
        value = "openrouter"
    set_last_provider(value)
    log.info("Model answered via %s", provider_label(value))
    return value


def provider_label(name: str | None = None) -> str:
    value = (name or last_provider() or PRIMARY_PROVIDER or "unknown").strip().lower()
    if "ollama" in value:
        return "Ollama (backup)" if PRIMARY_PROVIDER == "openrouter" else "Ollama"
    if "openrouter" in value:
        return "OpenRouter"
    return value


def _port_open(host: str, port: int) -> bool:
    sock = socket.socket()
    sock.settimeout(0.4)
    try:
        sock.connect((host, port))
        return True
    except OSError:
        return False
    finally:
        sock.close()


def _wsl_gateway() -> str | None:
    try:
        with open("/proc/net/route", encoding="utf-8") as routes:
            next(routes)
            for line in routes:
                fields = line.split()
                if fields[1] == "00000000":
                    raw = int(fields[2], 16)
                    return ".".join(str((raw >> (8 * i)) & 0xFF) for i in range(4))
    except OSError:
        return None
    return None


def configure_ollama_host() -> str:
    """Point Ollama clients at a host that actually answers.

    In WSL, 127.0.0.1 often does not reach Ollama on Windows. The gateway does.
    Day 2 skipped this search whenever OLLAMA_HOST was set, including a broken
    localhost value, so this always probes.
    """
    port = config.models.ollama.port
    candidates: list[str] = []
    existing = os.getenv("OLLAMA_HOST", "").strip()
    if existing:
        candidates.append(existing.removeprefix("http://").removeprefix("https://").split("/")[0])
    candidates.append(f"127.0.0.1:{port}")
    if Path("/proc/sys/fs/binfmt_misc/WSLInterop").exists():
        gateway = _wsl_gateway()
        if gateway:
            candidates.append(f"{gateway}:{port}")

    seen: set[str] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        host, _, port_text = candidate.partition(":")
        if _port_open(host, int(port_text or port)):
            url = f"http://{host}:{port_text or port}"
            os.environ["OLLAMA_HOST"] = url
            log.info("Ollama is reachable at %s", url)
            return url
    raise SystemExit(
        "Ollama is not reachable. Start it on Windows, then try again. "
        "The runbook search needs it even when OpenRouter is working."
    )


OLLAMA_BASE_URL = configure_ollama_host()

ollama_model = init_chat_model(
    config.models.ollama.model,
    model_provider="ollama",
    base_url=OLLAMA_BASE_URL,
    keep_alive="24h",
    reasoning="low",
    client_kwargs={"timeout": config.models.ollama.timeout_seconds},
)

openrouter_model = None
use_openrouter = config.models.primary == "openrouter" and secrets.openrouter_api_key is not None
if use_openrouter:
    # langchain-openrouter reads timeout in milliseconds.
    openrouter_model = init_chat_model(
        config.models.openrouter.model,
        model_provider="openrouter",
        timeout=config.models.openrouter.timeout_seconds * 1000,
        max_retries=0,
        max_tokens=config.models.openrouter.max_tokens,
    )
    primary_model = openrouter_model
    PRIMARY_PROVIDER = "openrouter"
    set_last_provider("openrouter")
else:
    if config.models.primary == "openrouter":
        log.warning("OPENROUTER_API_KEY is missing. Starting on Ollama.")
    else:
        log.info("Starting on Ollama (%s).", config.models.ollama.model)
    primary_model = ollama_model
    PRIMARY_PROVIDER = "ollama"
    set_last_provider("ollama")
