import { useRef, useState } from "react"
import { askAgent, decideApproval, readChatStream } from "../api/triage"
import type { ApprovalAction, ChatLine } from "../types"

function nextId() {
  return `${Date.now()}-${Math.random().toString(16).slice(2)}`
}

export function useAskAgent() {
  const [lines, setLines] = useState<ChatLine[]>([])
  const [busy, setBusy] = useState(false)
  const [approvals, setApprovals] = useState<ApprovalAction[]>([])
  const threadId = useRef<string | null>(null)
  const pending = useRef<ApprovalAction[]>([])

  function add(role: ChatLine["role"], text: string) {
    setLines((current) => [...current, { id: nextId(), role, text }])
  }

  function appendAnswer(text: string) {
    if (!text) return
    setLines((current) => {
      const last = current[current.length - 1]
      if (last?.role === "agent") {
        const next = text.startsWith(last.text) ? text : last.text + text
        return [...current.slice(0, -1), { ...last, text: next }]
      }
      return [...current, { id: nextId(), role: "agent", text }]
    })
  }

  async function consume(response: Response) {
    await readChatStream(response, {
      onThread: (id) => {
        threadId.current = id
      },
      onAnswer: (text) => appendAnswer(text),
      onTool: (text) => add("tool", text),
      onApproval: (payload) => {
        pending.current = payload.action_requests || []
        setApprovals(pending.current)
      },
      onError: (text) => add("error", text),
    })
  }

  async function send(message: string) {
    const text = message.trim()
    if (!text || busy) return
    add("you", text)
    setBusy(true)
    try {
      await consume(await askAgent(text, threadId.current))
    } catch (error) {
      add("error", error instanceof Error ? error.message : "The agent could not take that question.")
    } finally {
      setBusy(false)
    }
  }

  async function decide(index: number, decision: "approve" | "reject") {
    if (!threadId.current) return
    const decisions = pending.current.map((_, i) => ({
      decision: i === index ? decision : ("reject" as const),
    }))
    pending.current = []
    setApprovals([])
    setBusy(true)
    try {
      await consume(await decideApproval(threadId.current, decisions))
    } catch (error) {
      add("error", error instanceof Error ? error.message : "Could not send that decision.")
    } finally {
      setBusy(false)
    }
  }

  return { lines, busy, approvals, send, decide }
}
