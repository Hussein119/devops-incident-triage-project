import { useEffect, useRef, useState, type FormEvent } from "react"
import type { ApprovalAction, ChatLine } from "../types"
import { Button } from "./Button"
import { Input } from "./Input"

type Props = {
  lines: ChatLine[]
  busy: boolean
  approvals: ApprovalAction[]
  onSend: (message: string) => Promise<void>
  onDecide: (index: number, decision: "approve" | "reject") => Promise<void>
}

export function AskPanel({ lines, busy, approvals, onSend, onDecide }: Props) {
  const [open, setOpen] = useState(false)
  const [message, setMessage] = useState("")
  const [seenApprovals, setSeenApprovals] = useState(0)
  const logRef = useRef<HTMLDivElement>(null)
  const inputRef = useRef<HTMLInputElement | HTMLTextAreaElement>(null)

  if (approvals.length !== seenApprovals) {
    setSeenApprovals(approvals.length)
    if (approvals.length > 0) setOpen(true)
  }

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight })
  }, [lines, open])

  useEffect(() => {
    if (!open) return
    inputRef.current?.focus()
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false)
    }
    document.addEventListener("keydown", onKey)
    return () => document.removeEventListener("keydown", onKey)
  }, [open])

  async function submit(event: FormEvent) {
    event.preventDefault()
    const text = message.trim()
    if (!text) return
    setMessage("")
    await onSend(text)
  }

  return (
    <>
      <button
        type="button"
        className="ask-fab"
        aria-expanded={open}
        aria-controls="ask-popup"
        onClick={() => setOpen((current) => !current)}
      >
        {open ? "Close ask" : "Ask"}
        {approvals.length > 0 ? <span className="ask-fab-badge">{approvals.length}</span> : null}
      </button>
      <section
        id="ask-popup"
        className={`ask ask-popup${open ? " is-open" : ""}`}
        hidden={!open}
        role="dialog"
        aria-modal="false"
        aria-label="Ask the agent"
      >
        <div className="ask-popup-head">
          <h2>Ask the agent</h2>
          <Button variant="ghost" onClick={() => setOpen(false)}>
            Close
          </Button>
        </div>
        <p>The worker already triages new pages. Ask only when you want a written answer.</p>
        <div className="ask-log" ref={logRef} aria-live="polite">
          {lines.length === 0 ? (
            <p className="empty">Answers will land here.</p>
          ) : (
            lines.map((line, index) => (
              <p
                key={line.id}
                className={`ask-line ${line.role}${busy && index === lines.length - 1 && line.role === "agent" ? " is-live" : ""}`}
              >
                {line.role === "you" ? "You: " : ""}
                {line.text}
              </p>
            ))
          )}
        </div>
        {approvals.length > 0 ? (
          <div className="approval">
            {approvals.map((action, index) => (
              <div key={`${action.name}-${index}`} className="approval-item">
                <span>{action.name || "This action"} needs approval</span>
                <Button variant="primary" onClick={() => void onDecide(index, "approve")}>
                  Approve
                </Button>
                <Button onClick={() => void onDecide(index, "reject")}>Reject</Button>
              </div>
            ))}
          </div>
        ) : null}
        <form onSubmit={(event) => void submit(event)}>
          <Input
            ref={inputRef}
            value={message}
            maxLength={4000}
            placeholder="Why is payments failing?"
            aria-label="Question for the agent"
            onChange={(event) => setMessage(event.target.value)}
          />
          <Button type="submit" variant="primary" disabled={busy}>
            {busy ? "Waiting" : "Ask"}
          </Button>
        </form>
      </section>
    </>
  )
}
