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
  const [message, setMessage] = useState("")
  const logRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    logRef.current?.scrollTo({ top: logRef.current.scrollHeight })
  }, [lines])

  async function submit(event: FormEvent) {
    event.preventDefault()
    const text = message.trim()
    if (!text) return
    setMessage("")
    await onSend(text)
  }

  return (
    <section className="ask">
      <h2>Ask the agent</h2>
      <p>Optional. The background worker already triages new pages. Use this when you want a written answer.</p>
      <form onSubmit={(event) => void submit(event)}>
        <Input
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
      <div className="ask-log" ref={logRef} aria-live="polite">
        {lines.length === 0 ? (
          <p className="empty">Answers will land here.</p>
        ) : (
          lines.map((line) => (
            <p key={line.id} className={`ask-line ${line.role}`}>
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
    </section>
  )
}
