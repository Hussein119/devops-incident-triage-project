import type { Incident, IncidentFilters, Overview } from "../types"

type Props = {
  overview: Overview | null
  rows: Incident[]
  total: number
  limit: number
  offset: number
  filters: IncidentFilters
  selectedId: number | null
  onFilters: (next: Partial<IncidentFilters>) => void
  onOffset: (value: number) => void
  onOpen: (row: Incident) => void
  onCreate: () => void
  onDelete: (row: Incident) => void
}

export function IncidentLedger({
  overview,
  rows,
  total,
  limit,
  offset,
  filters,
  selectedId,
  onFilters,
  onOffset,
  onOpen,
  onCreate,
  onDelete,
}: Props) {
  const counts = overview?.incidents

  return (
    <section className="ledger">
      <div className="ledger-head">
        <div>
          <h2>Saved incidents</h2>
          <p>Filter, open a row, or add a manual incident. Changes stay on this board after save.</p>
        </div>
        <span className="muted">
          {counts?.high || 0} high, {counts?.mid || 0} mid, {counts?.low || 0} low, {counts?.total || 0} stored
        </span>
      </div>
      <div className="toolbar">
        <select
          aria-label="Filter priority"
          value={filters.priority}
          onChange={(event) => onFilters({ priority: event.target.value })}
        >
          <option value="">All priorities</option>
          <option value="high">high</option>
          <option value="mid">mid</option>
          <option value="low">low</option>
        </select>
        <select
          aria-label="Filter service"
          value={filters.service}
          onChange={(event) => onFilters({ service: event.target.value })}
        >
          <option value="">All services</option>
          <option value="api">api</option>
          <option value="payments">payments</option>
          <option value="worker">worker</option>
        </select>
        <input
          type="search"
          value={filters.query}
          placeholder="Search error or correlation ID"
          aria-label="Search incidents"
          onChange={(event) => onFilters({ query: event.target.value })}
        />
        <button type="button" onClick={() => onOffset(Math.max(0, offset - limit))} disabled={offset <= 0}>
          Previous
        </button>
        <button type="button" onClick={() => onOffset(offset + limit)} disabled={offset + limit >= total}>
          Next
        </button>
        <button type="button" className="primary" onClick={onCreate}>
          Add incident
        </button>
      </div>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Priority</th>
              <th>Service</th>
              <th>Error</th>
              <th>Correlation ID</th>
              <th>Solution</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr className="empty-row">
                <td colSpan={6}>No incidents match this view. Add one, or wait for the worker to save a page.</td>
              </tr>
            ) : (
              rows.map((row) => (
                <tr
                  key={row.id}
                  className={row.id === selectedId ? "active" : ""}
                  onClick={() => onOpen(row)}
                >
                  <td className={`priority ${row.priority}`}>{row.priority}</td>
                  <td>{row.service}</td>
                  <td>{row.error_type}</td>
                  <td className="mono">{row.correlation_id}</td>
                  <td>{row.solution}</td>
                  <td>
                    <div className="row-actions">
                      <button
                        type="button"
                        onClick={(event) => {
                          event.stopPropagation()
                          onOpen(row)
                        }}
                      >
                        Edit
                      </button>
                      <button
                        type="button"
                        className="danger"
                        onClick={(event) => {
                          event.stopPropagation()
                          onDelete(row)
                        }}
                      >
                        Delete
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="incident-cards">
        {rows.length === 0 ? (
          <p className="empty">No incidents match this view. Add one, or wait for the worker to save a page.</p>
        ) : (
          rows.map((row) => (
            <article key={row.id} className={`incident-card ${row.id === selectedId ? "active" : ""}`}>
              <button type="button" className="card-open" onClick={() => onOpen(row)}>
                <span className={`priority ${row.priority}`}>{row.priority}</span>
                <strong>{row.error_type}</strong>
                <span>{row.service}</span>
                <span className="mono">{row.correlation_id}</span>
                <span>{row.solution}</span>
              </button>
              <div className="row-actions">
                <button type="button" onClick={() => onOpen(row)}>
                  Edit
                </button>
                <button type="button" className="danger" onClick={() => onDelete(row)}>
                  Delete
                </button>
              </div>
            </article>
          ))
        )}
      </div>
    </section>
  )
}
