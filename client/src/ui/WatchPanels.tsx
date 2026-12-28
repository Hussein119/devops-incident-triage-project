import { useEffect, useRef } from "react"
import type { FaultGroup, GithubIssue, Overview, PipelineEvent, TriagePage } from "../types"
import { Card } from "./Card"
import { Sidebar } from "./Sidebar"

function safeLink(url: string | undefined) {
  return typeof url === "string" && url.startsWith("https://github.com/")
}

export function WatchPanels({
  overview,
  onFault,
}: {
  overview: Overview | null
  onFault: (service: string, errorType: string) => void
}) {
  const events = overview?.pipeline.events || []
  const faults = (overview?.errors || []).filter((item) => item.error_type)
  const pages = overview?.pipeline.pages || []
  const issues = overview?.issues || []
  const feedRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (feedRef.current) feedRef.current.scrollTop = feedRef.current.scrollHeight
  }, [events.length])

  return (
    <Sidebar label="Watch panels">
      <Card title="Background activity" description="Log ticks, page reads, the model call, GitHub, then the database write.">
        <div className="feed" ref={feedRef} aria-live="polite">
          {events.length === 0 ? (
            <p className="empty">Background work will show here.</p>
          ) : (
            events.map((event: PipelineEvent, index) => (
              <div key={`${event.ts}-${index}`} className={`feed-item ${event.kind || ""}`}>
                <time>{event.ts || ""}</time>
                <span>{event.message || event.kind}</span>
              </div>
            ))
          )}
        </div>
      </Card>

      <Card title="Open faults" description="Grouped from the shared backend log. Select one to filter the saved rows.">
        {faults.length === 0 ? (
          <p className="empty">No grouped faults in the current logs.</p>
        ) : (
          faults.map((group: FaultGroup) => (
            <button
              key={`${group.service}-${group.error_type}`}
              type="button"
              className="fault"
              onClick={() => onFault(group.service, group.error_type || "")}
            >
              <strong>{group.error_type}</strong>
              <span>
                {group.service}, {group.kind}, {group.count} seen
              </span>
            </button>
          ))
        )}
      </Card>

      <Card title="Triage pages">
        {pages.length === 0 ? (
          <p className="empty">No pages triaged yet.</p>
        ) : (
          pages.map((page: TriagePage, index) => (
            <div key={page.id ?? index} className="issue">
              {page.service} page {page.page}, model {page.llm_called ? "called" : "skipped"}, saved {page.saved_rows}
            </div>
          ))
        )}
      </Card>

      <Card title="GitHub issues">
        {issues.length === 0 ? (
          <p className="empty">{overview?.dry_run ? "Dry-run is on. No issues sent yet." : "None yet."}</p>
        ) : (
          issues.map((issue: GithubIssue, index) => (
            <div key={`${issue.service}-${issue.error_type}-${index}`} className="issue">
              <span>{issue.title || `${issue.service} ${issue.error_type}`}</span>
              {issue.not_sent || issue.status === "dry_run" ? (
                <span className="badge">not sent</span>
              ) : safeLink(issue.issue_url) ? (
                <a href={issue.issue_url} target="_blank" rel="noopener noreferrer">
                  Open issue
                </a>
              ) : null}
            </div>
          ))
        )}
      </Card>
    </Sidebar>
  )
}
