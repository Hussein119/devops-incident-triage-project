import { useEffect, useState, type FormEvent } from "react"
import type { Incident, IncidentWrite, Kind, Priority } from "../types"

const emptyForm = (service: string): IncidentWrite => ({
  correlation_id: null,
  service,
  kind: "business",
  priority: "low",
  error_type: "Manual",
  runbook: null,
  github_url: null,
  message: "",
  solution: "",
})

function formFromIncident(incident: Incident): IncidentWrite {
  return {
    correlation_id: incident.correlation_id || null,
    service: incident.service,
    kind: incident.kind,
    priority: incident.priority,
    error_type: incident.error_type || "",
    runbook: incident.runbook || null,
    github_url: incident.github_url || null,
    message: incident.message || "",
    solution: incident.solution || "",
  }
}

type Props = {
  open: boolean
  incident: Incident | null
  defaultService: string
  confirmDelete: Incident | null
  onClose: () => void
  onSave: (id: number | null, body: IncidentWrite) => Promise<void>
  onAskDelete: (row: Incident | null) => void
  onConfirmDelete: () => Promise<void>
}

export function IncidentDrawer({
  open,
  incident,
  defaultService,
  confirmDelete,
  onClose,
  onSave,
  onAskDelete,
  onConfirmDelete,
}: Props) {
  const [form, setForm] = useState<IncidentWrite>(() =>
    incident ? formFromIncident(incident) : emptyForm(defaultService),
  )
  const [saving, setSaving] = useState(false)

  useEffect(() => {
    if (!open && !confirmDelete) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose()
    }
    document.addEventListener("keydown", onKey)
    document.body.style.overflow = "hidden"
    return () => {
      document.removeEventListener("keydown", onKey)
      document.body.style.overflow = ""
    }
  }, [open, confirmDelete, onClose])

  async function submit(event: FormEvent) {
    event.preventDefault()
    setSaving(true)
    try {
      await onSave(incident?.id ?? null, {
        ...form,
        correlation_id: form.correlation_id?.trim() || null,
        error_type: form.error_type.trim() || "Manual",
        runbook: form.runbook?.trim() || null,
        github_url: form.github_url?.trim() || null,
      })
    } finally {
      setSaving(false)
    }
  }

  if (!open && !confirmDelete) return null

  return (
    <>
      <button type="button" className="scrim" aria-label="Close panel" onClick={onClose} />
      {confirmDelete ? (
        <div className="confirm" role="dialog" aria-labelledby="confirm-title">
          <h2 id="confirm-title">Delete this incident?</h2>
          <p>
            {confirmDelete.error_type} on {confirmDelete.service}
            {confirmDelete.correlation_id ? ` (${confirmDelete.correlation_id})` : ""} will be removed from the saved
            rows.
          </p>
          <div className="row-actions">
            <button type="button" className="danger solid" onClick={() => void onConfirmDelete()}>
              Delete incident
            </button>
            <button type="button" onClick={() => onAskDelete(null)}>
              Keep it
            </button>
          </div>
        </div>
      ) : (
        <aside className="drawer" role="dialog" aria-labelledby="drawer-title">
          <h2 id="drawer-title">{incident ? incident.error_type || "Incident" : "New incident"}</h2>
          <form className="form-grid" onSubmit={(event) => void submit(event)}>
            <label className="wide">
              Correlation ID
              <input
                value={form.correlation_id || ""}
                onChange={(event) => setForm({ ...form, correlation_id: event.target.value })}
              />
            </label>
            <label>
              Service
              <select value={form.service} onChange={(event) => setForm({ ...form, service: event.target.value })}>
                <option>api</option>
                <option>payments</option>
                <option>worker</option>
              </select>
            </label>
            <label>
              Kind
              <select
                value={form.kind}
                onChange={(event) => setForm({ ...form, kind: event.target.value as Kind })}
              >
                <option>business</option>
                <option>exception</option>
              </select>
            </label>
            <label>
              Priority
              <select
                value={form.priority}
                onChange={(event) => setForm({ ...form, priority: event.target.value as Priority })}
              >
                <option>low</option>
                <option>mid</option>
                <option>high</option>
              </select>
            </label>
            <label>
              Error type
              <input
                value={form.error_type}
                onChange={(event) => setForm({ ...form, error_type: event.target.value })}
              />
            </label>
            <label className="wide">
              Runbook
              <input
                value={form.runbook || ""}
                onChange={(event) => setForm({ ...form, runbook: event.target.value })}
              />
            </label>
            <label className="wide">
              GitHub URL
              <input
                value={form.github_url || ""}
                onChange={(event) => setForm({ ...form, github_url: event.target.value })}
              />
            </label>
            <label className="wide">
              Message
              <textarea
                value={form.message}
                onChange={(event) => setForm({ ...form, message: event.target.value })}
              />
            </label>
            <label className="wide">
              Solution
              <textarea
                value={form.solution}
                onChange={(event) => setForm({ ...form, solution: event.target.value })}
              />
            </label>
            <div className="wide row-actions">
              <button type="submit" className="primary" disabled={saving}>
                {incident ? "Save changes" : "Create incident"}
              </button>
              <button type="button" onClick={onClose}>
                Close
              </button>
            </div>
          </form>
        </aside>
      )}
    </>
  )
}
