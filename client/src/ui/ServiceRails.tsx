import type { FaultGroup, ServiceSnapshot } from "../types"

type Props = {
  services: ServiceSnapshot[]
  errors: FaultGroup[]
  selected: string
  onSelect: (name: string) => void
}

function railState(service: ServiceSnapshot, errors: FaultGroup[]) {
  const hits = errors.filter((item) => item.service === service.name && item.error_type)
  if (hits.some((item) => item.kind === "exception") || (service.disk_used_pct || 0) > 90) return "is-fault"
  if (hits.length || (service.error_rate || 0) > 0.02) return "is-warn"
  return "is-ok"
}

export function ServiceRails({ services, errors, selected, onSelect }: Props) {
  if (!services.length) {
    return <p className="empty">Waiting for service status.</p>
  }

  return (
    <section className="rails" aria-label="Service status">
      {services.map((service) => {
        const state = railState(service, errors)
        const count = errors.filter((item) => item.service === service.name && item.error_type).length
        const replicas = service.replicas ?? 0
        return (
          <button
            key={service.name}
            type="button"
            className={`rail ${state}`}
            aria-pressed={service.name === selected}
            onClick={() => onSelect(service.name)}
          >
            <span className="rail-state">{state === "is-ok" ? "Steady" : state === "is-warn" ? "Watch" : "Fault"}</span>
            <span className="rail-name">{service.name}</span>
            {state === "is-ok" ? (
              <span className="rail-meta">
                {replicas} {replicas === 1 ? "replica" : "replicas"}
              </span>
            ) : (
              <>
                <span className="rail-meta">
                  {service.env || "unknown"} environment, {replicas} {replicas === 1 ? "replica" : "replicas"}
                </span>
                <span className="rail-stats">
                  <span>p95 {service.p95_ms ?? "—"} ms</span>
                  <span>errors {Math.round((service.error_rate || 0) * 1000) / 10}%</span>
                  {service.disk_used_pct != null ? <span>disk {service.disk_used_pct}%</span> : null}
                  <span>
                    {count} {count === 1 ? "fault type" : "fault types"}
                  </span>
                </span>
              </>
            )}
          </button>
        )
      })}
    </section>
  )
}
