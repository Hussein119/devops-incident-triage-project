import type {
  ApprovalPayload,
  IncidentList,
  IncidentWrite,
  LogsPayload,
  Overview,
} from "../types"

async function readJson<T>(response: Response, fallback: string): Promise<T> {
  if (!response.ok) {
    const body = await response.json().catch(() => ({} as { detail?: string }))
    throw new Error(typeof body.detail === "string" ? body.detail : fallback)
  }
  return response.json() as Promise<T>
}

export async function getOverview(): Promise<Overview> {
  return readJson(await fetch("/overview"), "Could not load the live board.")
}

export async function getLogs(service: string, page: number): Promise<LogsPayload> {
  const params = new URLSearchParams({ service, page: String(page) })
  return readJson(await fetch(`/logs?${params}`), `Could not load logs for ${service}.`)
}

export async function listIncidents(params: {
  limit: number
  offset: number
  priority?: string
  service?: string
  q?: string
}): Promise<IncidentList> {
  const query = new URLSearchParams({
    limit: String(params.limit),
    offset: String(params.offset),
  })
  if (params.priority) query.set("priority", params.priority)
  if (params.service) query.set("service", params.service)
  if (params.q) query.set("q", params.q)
  return readJson(await fetch(`/incidents?${query}`), "Could not load saved incidents.")
}

export async function saveIncident(id: number | null, body: IncidentWrite): Promise<void> {
  const response = await fetch(id ? `/incidents/id/${id}` : "/incidents", {
    method: id ? "PUT" : "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  })
  await readJson(response, "Could not save that incident.")
}

export async function deleteIncident(id: number): Promise<void> {
  const response = await fetch(`/incidents/id/${id}`, { method: "DELETE" })
  await readJson(response, "Could not delete that incident.")
}

export function connectOverviewStream(
  onData: (overview: Overview) => void,
  onError: () => void,
): () => void {
  let source: EventSource | null = null
  let closed = false
  let retry = 0

  const open = () => {
    if (closed) return
    source = new EventSource("/pipeline/stream")
    source.onmessage = (event) => {
      try {
        onData(JSON.parse(event.data) as Overview)
      } catch {
        onError()
      }
    }
    source.onerror = () => {
      source?.close()
      if (closed) return
      onError()
      retry = window.setTimeout(open, 4000)
    }
  }

  open()
  return () => {
    closed = true
    window.clearTimeout(retry)
    source?.close()
  }
}

type StreamHandlers = {
  onThread?: (threadId: string) => void
  onAnswer?: (text: string) => void
  onTool?: (text: string) => void
  onApproval?: (payload: ApprovalPayload) => void
  onError?: (text: string) => void
}

export async function readChatStream(response: Response, handlers: StreamHandlers): Promise<void> {
  if (!response.body) {
    handlers.onError?.("The agent could not take that question.")
    return
  }
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ""
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const parts = buffer.split("\n\n")
    buffer = parts.pop() ?? ""
    for (const part of parts) {
      let event = "message"
      let data = ""
      for (const line of part.split("\n")) {
        if (line.startsWith("event: ")) event = line.slice(7)
        if (line.startsWith("data: ")) data += line.slice(6)
      }
      if (!data) continue
      let payload: unknown = data
      try {
        payload = JSON.parse(data)
      } catch {
        payload = data
      }
      if (event === "thread" && payload && typeof payload === "object" && "thread_id" in payload) {
        handlers.onThread?.(String((payload as { thread_id: string }).thread_id))
      }
      if (event === "answer" && payload && typeof payload === "object" && "text" in payload) {
        handlers.onAnswer?.(String((payload as { text: string }).text))
      }
      if (event === "tool_requested" && payload && typeof payload === "object") {
        handlers.onTool?.(`Looking up ${(payload as { name?: string }).name || "a tool"}`)
      }
      if (event === "tool_finished" && payload && typeof payload === "object") {
        const item = payload as { ok?: boolean; name?: string }
        handlers.onTool?.(`${item.ok === false ? "Could not finish" : "Finished"} ${item.name || "tool"}`)
      }
      if (event === "approval") handlers.onApproval?.((payload || {}) as ApprovalPayload)
      if (event === "error") {
        handlers.onError?.(typeof payload === "string" ? payload : "The agent failed. Try again.")
      }
    }
  }
}

export async function askAgent(message: string, threadId: string | null): Promise<Response> {
  const response = await fetch("/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, thread_id: threadId }),
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({} as { detail?: string }))
    throw new Error(typeof body.detail === "string" ? body.detail : "The agent could not take that question.")
  }
  return response
}

export async function decideApproval(
  threadId: string,
  decisions: { decision: "approve" | "reject" }[],
): Promise<Response> {
  const response = await fetch(`/threads/${threadId}/approval/stream`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decisions }),
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({} as { detail?: string }))
    throw new Error(typeof body.detail === "string" ? body.detail : "Could not send that decision.")
  }
  return response
}
