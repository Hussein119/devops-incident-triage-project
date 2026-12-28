# Plan: Spring Boot log triage pipeline

A standalone simulator writes one Spring Boot log for `api`, `payments`, and `worker`. Every 30 seconds it appends more lines. The triage app starts separately, reads that file, pages it, calls the model once per error page, opens GitHub issues for high errors, then stores the response.

**Status:** pipeline implemented after trace `01a2b929-9026-71a6-bc53-52aeb0c3c514` stalled on a 4096-token model call and never saved incidents.

## Why this shape

The earlier design asked a deep agent to walk every service with many tool calls. The recorded run spent nine model calls, then overflowed the context window on the save step. Paging the logs and using one call per page keeps each prompt small. The UI only visualises the background work and edits stored rows.

## 1. Design

```text
start_logs.py / 30s simulator
      |  data/logs/app.log
      v
app/logs.py     parse, redact, classify, page     (files, not HTTP)
      v
app/pipeline.py one LLM call per error page
      v
GitHub issues for high findings
      v
SQLite save of incidents + model response
      v
UI: background feed + incident CRUD
```

Rules:

1. Log files are the source of truth. Code and the agent read them directly.
2. HTTP routes exist for the UI.
3. The model sees one page at a time.
4. GitHub runs before the database write.
5. Redaction happens as soon as a line is parsed.

## 2. Logs

`start_logs.py` writes one file with banners, startup, every endpoint, request and response bodies, system health lines, and Java stacks. The first snapshot is deterministic and still contains 17 labelled errors for tests. Later ticks append live traffic.

## 3. Pipeline

- Cursor per service in SQLite
- Page size from `config.json`
- No model call when a page has no errors
- One model call when a page has errors
- High findings open issues
- Findings and the raw model text are stored afterwards

## 4. UI

The React client shows pipeline events, paged logs, GitHub links, and a CRUD table. It stays current from the live stream. It does not drive triage.

## 5. Done when

- The standalone simulator writes one full backend log that grows every 30 seconds
- The triage app starts after that file exists and does not generate logs
- The worker pages the files and calls the model once per error page
- High errors get GitHub issues, then rows land in SQLite with the model response
- The UI shows background progress and CRUD
- Unit tests cover parsing, pagination, one call per page, save-after-GitHub, and CRUD
