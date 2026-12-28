export type Priority = "high" | "mid" | "low"
export type ServiceName = "api" | "payments" | "worker"
export type Kind = "exception" | "business"
export type LogLevel = "" | "ERROR" | "WARN" | "INFO"

export type ServiceSnapshot = {
  name: string
  env?: string
  replicas?: number
  p95_ms?: number
  error_rate?: number
  disk_used_pct?: number | null
}

export type FaultGroup = {
  service: string
  error_type?: string
  kind?: Kind
  count?: number
  first_seen?: string
  last_seen?: string
  message?: string
  skipped_malformed_lines?: number
}

export type PipelineEvent = {
  ts?: string
  kind?: string
  message?: string
}

export type TriagePage = {
  id?: number
  service: string
  page: number
  llm_called?: number | boolean
  saved_rows?: number
}

export type GithubIssue = {
  service?: string
  error_type?: string
  title?: string
  issue_url?: string
  status?: string
  not_sent?: boolean
}

export type PipelineStatus = {
  state?: string
  last_log_tick?: string | null
  last_triage?: string | null
  current?: { service?: string; page?: number } | null
  llm_calls?: number
}

export type Overview = {
  provider: string
  dry_run: boolean
  pipeline: {
    status?: PipelineStatus
    events?: PipelineEvent[]
    pages?: TriagePage[]
  }
  services: ServiceSnapshot[]
  errors: FaultGroup[]
  issues: GithubIssue[]
  incidents: { total: number; high: number; mid: number; low: number }
}

export type LogEvent = {
  ts?: string
  level?: string
  correlation_id?: string
  error_type?: string
  message?: string
  raw?: string
  stack?: string
}

export type LogsPayload = {
  service: string
  page: number
  pages: number
  total: number
  events: LogEvent[]
}

export type Incident = {
  id: number
  correlation_id: string
  service: string
  kind: Kind
  error_type: string
  message: string
  solution: string
  priority: Priority
  runbook?: string | null
  github_url?: string | null
  llm_response?: string | null
}

export type IncidentWrite = {
  correlation_id: string | null
  service: string
  kind: Kind
  priority: Priority
  error_type: string
  runbook: string | null
  github_url: string | null
  message: string
  solution: string
}

export type IncidentList = {
  items: Incident[]
  total: number
  limit: number
  offset: number
}

export type IncidentFilters = {
  priority: string
  service: string
  query: string
}

export type ChatLine = {
  id: string
  role: "you" | "agent" | "tool" | "error"
  text: string
}

export type ApprovalAction = {
  name?: string
}

export type ApprovalPayload = {
  action_requests?: ApprovalAction[]
}
