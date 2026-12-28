import { useState, type FormEvent } from "react"
import type { Incident, IncidentWrite, Kind, Priority } from "../types"
import { Button } from "./Button"
import { Input } from "./Input"
import { Modal } from "./Modal"
import { Select } from "./Select"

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

  if (confirmDelete) {
    return (
      <Modal open title="Delete this incident?" onClose={onClose}>
        <p>
          {confirmDelete.error_type} on {confirmDelete.service}
          {confirmDelete.correlation_id ? ` (${confirmDelete.correlation_id})` : ""} will be removed from the saved
          rows.
        </p>
        <div className="row-actions">
          <Button variant="danger" className="solid" onClick={() => void onConfirmDelete()}>
            Delete incident
          </Button>
          <Button onClick={() => onAskDelete(null)}>Keep it</Button>
        </div>
      </Modal>
    )
  }

  return (
    <Modal
      open={open}
      title={incident ? incident.error_type || "Incident" : "New incident"}
      variant="drawer"
      onClose={onClose}
    >
      <form className="form-grid" onSubmit={(event) => void submit(event)}>
        <Input
          wide
          label="Correlation ID"
          value={form.correlation_id || ""}
          onChange={(event) => setForm({ ...form, correlation_id: event.target.value })}
        />
        <Select label="Service" value={form.service} onChange={(event) => setForm({ ...form, service: event.target.value })}>
          <option>api</option>
          <option>payments</option>
          <option>worker</option>
        </Select>
        <Select
          label="Kind"
          value={form.kind}
          onChange={(event) => setForm({ ...form, kind: event.target.value as Kind })}
        >
          <option>business</option>
          <option>exception</option>
        </Select>
        <Select
          label="Priority"
          value={form.priority}
          onChange={(event) => setForm({ ...form, priority: event.target.value as Priority })}
        >
          <option>low</option>
          <option>mid</option>
          <option>high</option>
        </Select>
        <Input
          label="Error type"
          value={form.error_type}
          onChange={(event) => setForm({ ...form, error_type: event.target.value })}
        />
        <Input
          wide
          label="Runbook"
          value={form.runbook || ""}
          onChange={(event) => setForm({ ...form, runbook: event.target.value })}
        />
        <Input
          wide
          label="GitHub URL"
          value={form.github_url || ""}
          onChange={(event) => setForm({ ...form, github_url: event.target.value })}
        />
        <Input
          wide
          multiline
          label="Message"
          value={form.message}
          onChange={(event) => setForm({ ...form, message: event.target.value })}
        />
        <Input
          wide
          multiline
          label="Solution"
          value={form.solution}
          onChange={(event) => setForm({ ...form, solution: event.target.value })}
        />
        <div className="wide row-actions">
          <Button type="submit" variant="primary" disabled={saving}>
            {incident ? "Save changes" : "Create incident"}
          </Button>
          <Button onClick={onClose}>Close</Button>
        </div>
      </form>
    </Modal>
  )
}
