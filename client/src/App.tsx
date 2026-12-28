import { useState } from "react"
import { deleteIncident, saveIncident } from "./api/triage"
import { useAskAgent } from "./chat/useAskAgent"
import { useLiveBoard } from "./live/useLiveBoard"
import type { Incident, IncidentWrite } from "./types"
import { AskPanel } from "./ui/AskPanel"
import { FaultsPanel } from "./ui/FaultsPanel"
import { Header } from "./ui/Header"
import { IncidentDrawer } from "./ui/IncidentDrawer"
import { IncidentLedger } from "./ui/IncidentLedger"
import { LogTape } from "./ui/LogTape"
import { ServiceRails } from "./ui/ServiceRails"
import { Toast } from "./ui/Toast"
import { WatchPanels } from "./ui/WatchPanels"

export default function App() {
  const board = useLiveBoard()
  const ask = useAskAgent()
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [editing, setEditing] = useState<Incident | null>(null)
  const [confirmDelete, setConfirmDelete] = useState<Incident | null>(null)

  function openCreate() {
    setEditing(null)
    setConfirmDelete(null)
    setDrawerOpen(true)
  }

  function openIncident(row: Incident) {
    setEditing(row)
    setConfirmDelete(null)
    setDrawerOpen(true)
  }

  function closePanels() {
    setDrawerOpen(false)
    setConfirmDelete(null)
  }

  async function handleSave(id: number | null, body: IncidentWrite) {
    try {
      await saveIncident(id, body)
      board.showToast(id ? "Incident updated." : "Incident created.")
      closePanels()
      if (body.correlation_id) {
        board.updateFilters({ query: body.correlation_id, priority: "" })
      }
      await board.refreshIncidents()
      await board.refreshOverview()
    } catch (error) {
      board.showToast(error instanceof Error ? error.message : "Could not save that incident.")
    }
  }

  async function handleDelete() {
    if (!confirmDelete) return
    try {
      await deleteIncident(confirmDelete.id)
      board.showToast("Incident deleted.")
      if (editing?.id === confirmDelete.id) closePanels()
      else setConfirmDelete(null)
      await board.refreshIncidents()
    } catch (error) {
      board.showToast(error instanceof Error ? error.message : "Could not delete that incident.")
    }
  }

  return (
    <div className="shell">
      <Header overview={board.overview} workerLabel={board.workerLabel} boardState={board.boardState} />
      <ServiceRails
        services={board.overview?.services || []}
        errors={board.overview?.errors || []}
        selected={board.logService}
        onSelect={board.chooseService}
      />
      <div className="primary-band">
        <FaultsPanel overview={board.overview} onFault={board.chooseFault} />
        <IncidentLedger
          overview={board.overview}
          rows={board.incidents}
          total={board.incidentTotal}
          limit={board.incidentLimit}
          offset={board.offset}
          filters={board.filters}
          selectedId={editing?.id ?? null}
          onFilters={board.updateFilters}
          onOffset={board.setOffset}
          onOpen={openIncident}
          onCreate={openCreate}
          onDelete={(row) => {
            setDrawerOpen(false)
            setConfirmDelete(row)
          }}
        />
      </div>
      <div className="secondary-band">
        <LogTape
          logs={board.logs}
          logsError={board.logsError}
          service={board.logService}
          level={board.logLevel}
          followLatest={board.followLatest}
          onService={(value) => board.chooseService(value)}
          onLevel={board.setLogLevel}
          onFollow={(value) => {
            board.setFollowLatest(value)
            if (value) board.setLogPage(1)
          }}
          onPrev={() => {
            board.setFollowLatest(false)
            board.setLogPage(Math.max(1, (board.logs?.page || 1) - 1))
          }}
          onNext={() => {
            board.setFollowLatest(false)
            board.setLogPage((board.logs?.page || 1) + 1)
          }}
        />
        <WatchPanels overview={board.overview} />
      </div>
      <AskPanel
        lines={ask.lines}
        busy={ask.busy}
        approvals={ask.approvals}
        onSend={ask.send}
        onDecide={ask.decide}
      />
      <IncidentDrawer
        key={drawerOpen ? String(editing?.id ?? "new") : confirmDelete ? `delete-${confirmDelete.id}` : "closed"}
        open={drawerOpen}
        incident={editing}
        defaultService={board.logService}
        confirmDelete={confirmDelete}
        onClose={closePanels}
        onSave={handleSave}
        onAskDelete={setConfirmDelete}
        onConfirmDelete={handleDelete}
      />
      <Toast message={board.toast} />
    </div>
  )
}
