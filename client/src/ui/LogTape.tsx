import { useEffect, useRef } from "react"
import type { LogsPayload } from "../types"
import { Button } from "./Button"
import { Select } from "./Select"

type Props = {
  logs: LogsPayload | null
  logsError: boolean
  service: string
  level: string
  followLatest: boolean
  onService: (value: string) => void
  onLevel: (value: string) => void
  onFollow: (value: boolean) => void
  onPrev: () => void
  onNext: () => void
}

export function LogTape({
  logs,
  logsError,
  service,
  level,
  followLatest,
  onService,
  onLevel,
  onFollow,
  onPrev,
  onNext,
}: Props) {
  const tapeRef = useRef<HTMLDivElement>(null)
  const events = (logs?.events || []).filter((event) => !level || event.level === level)
  const page = logs?.page || 1
  const pages = logs?.pages || 1

  useEffect(() => {
    if (followLatest && tapeRef.current) tapeRef.current.scrollTop = tapeRef.current.scrollHeight
  }, [events.length, followLatest, page])

  return (
    <section className="panel log-panel">
      <div className="panel-head">
        <h2>Live logs</h2>
        <p>Pick a service to filter the shared log. Follow stays on the newest page as lines arrive.</p>
      </div>
      <div className="toolbar">
        <Select aria-label="Service logs" value={service} onChange={(event) => onService(event.target.value)}>
          <option value="api">api</option>
          <option value="payments">payments</option>
          <option value="worker">worker</option>
        </Select>
        <Select aria-label="Log level" value={level} onChange={(event) => onLevel(event.target.value)}>
          <option value="">All levels</option>
          <option value="ERROR">Errors</option>
          <option value="WARN">Warnings</option>
          <option value="INFO">Info</option>
        </Select>
        <Button onClick={onPrev} disabled={page <= 1}>
          Previous page
        </Button>
        <Button onClick={onNext} disabled={page >= pages}>
          Next page
        </Button>
        <label className="check">
          <input type="checkbox" checked={followLatest} onChange={(event) => onFollow(event.target.checked)} />
          Follow latest
        </label>
        <span className="muted">
          Page {page} of {pages}, {logs?.total || 0} events
        </span>
      </div>
      <div className="tape" ref={tapeRef} aria-live="polite">
        {logsError ? (
          <p className="tape-empty">Could not load logs for {service}.</p>
        ) : !logs ? (
          <p className="tape-empty">Loading logs.</p>
        ) : events.length === 0 ? (
          <p className="tape-empty">No log events on this page yet.</p>
        ) : (
          events.map((event, index) => {
            const kind = (event.level || "").toLowerCase()
            return (
              <article key={`${event.ts}-${index}`} className={`log-line ${kind === "error" || kind === "warn" ? kind : ""}`}>
                <div>{[event.ts, event.level, event.error_type].filter(Boolean).join("  ")}</div>
                <div className="msg">{event.message || event.raw || ""}</div>
                {event.stack ? <span className="stack">{event.stack}</span> : null}
              </article>
            )
          })
        )}
      </div>
    </section>
  )
}
