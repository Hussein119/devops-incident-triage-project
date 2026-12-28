import type { FaultGroup, Overview } from "../types"

export function FaultsPanel({
  overview,
  onFault,
}: {
  overview: Overview | null
  onFault: (service: string, errorType: string) => void
}) {
  const faults = (overview?.errors || []).filter((item) => item.error_type)

  return (
    <section className="faults-panel" aria-label="Open faults">
      <div className="panel-head">
        <h2>Open faults</h2>
        <p>Select one to filter the saved rows.</p>
      </div>
      <div className="fault-list">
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
      </div>
    </section>
  )
}
