import type { Overview } from "../types"
import { Navbar } from "./Navbar"
import { ThemeToggle } from "./ThemeToggle"

type Props = {
  overview: Overview | null
  workerLabel: string
  boardState: "live" | "offline"
}

export function Header({ overview, workerLabel, boardState }: Props) {
  const failed = overview?.pipeline.status?.state === "failed" || boardState === "offline"
  const running = overview?.pipeline.status?.state === "running"
  const tick = overview?.pipeline.status?.last_log_tick
  const statusWord = failed ? "Fault" : running ? "Watch" : "Steady"

  return (
    <Navbar
      title="Incident triage"
      description="Watch api, payments, and worker from one board. The worker pages the shared log, saves findings, and this screen stays current as new lines arrive."
      actions={<ThemeToggle />}
      status={
        <div className={`status-chip ${failed ? "is-bad" : running ? "is-busy" : "is-ok"}`}>
          <strong>
            <span className="pulse" aria-hidden="true" />
            {statusWord}: {workerLabel}
          </strong>
          <span>{overview ? overview.provider : "Connecting"}</span>
          <span>{overview?.dry_run ? "GitHub dry-run is on" : "GitHub issues will be sent"}</span>
          <span>{tick ? `Last log tick ${tick}` : "Waiting for the first log tick"}</span>
        </div>
      }
    />
  )
}
