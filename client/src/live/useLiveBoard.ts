import { useCallback, useEffect, useRef, useState } from "react"
import { connectOverviewStream, getLogs, getOverview, listIncidents } from "../api/triage"
import type { Incident, IncidentFilters, LogsPayload, Overview } from "../types"

const INCIDENT_LIMIT = 10

export function useLiveBoard() {
  const [overview, setOverview] = useState<Overview | null>(null)
  const [logs, setLogs] = useState<LogsPayload | null>(null)
  const [logsError, setLogsError] = useState(false)
  const [incidents, setIncidents] = useState<Incident[]>([])
  const [incidentTotal, setIncidentTotal] = useState(0)
  const [logService, setLogService] = useState("api")
  const [logLevel, setLogLevel] = useState("")
  const [followLatest, setFollowLatest] = useState(true)
  const [logPage, setLogPage] = useState(1)
  const [filters, setFilters] = useState<IncidentFilters>({ priority: "", service: "", query: "" })
  const [offset, setOffset] = useState(0)
  const [boardState, setBoardState] = useState<"live" | "offline">("live")
  const [toast, setToast] = useState("")
  const followRef = useRef(followLatest)
  const serviceRef = useRef(logService)
  const pageRef = useRef(logPage)
  const filtersRef = useRef(filters)
  const offsetRef = useRef(offset)
  const toastTimer = useRef(0)

  useEffect(() => {
    followRef.current = followLatest
    serviceRef.current = logService
    pageRef.current = logPage
    filtersRef.current = filters
    offsetRef.current = offset
  }, [followLatest, logService, logPage, filters, offset])

  const showToast = useCallback((message: string) => {
    setToast(message)
    window.clearTimeout(toastTimer.current)
    toastTimer.current = window.setTimeout(() => setToast(""), 2400)
  }, [])

  const refreshLogs = useCallback(async () => {
    try {
      const page = followRef.current ? -1 : Math.max(1, pageRef.current)
      const payload = await getLogs(serviceRef.current, page)
      setLogs(payload)
      setLogsError(false)
      if (!followRef.current) setLogPage(payload.page || 1)
    } catch {
      setLogs(null)
      setLogsError(true)
    }
  }, [])

  const refreshIncidents = useCallback(async () => {
    try {
      const current = filtersRef.current
      const payload = await listIncidents({
        limit: INCIDENT_LIMIT,
        offset: offsetRef.current,
        priority: current.priority || undefined,
        service: current.service || undefined,
        q: current.query.trim() || undefined,
      })
      setIncidents(payload.items || [])
      setIncidentTotal(payload.total || 0)
    } catch {
      showToast("Could not load saved incidents.")
    }
  }, [showToast])

  const applyOverview = useCallback((data: Overview) => {
    setOverview(data)
    setBoardState("live")
  }, [])

  useEffect(() => {
    let cancelled = false
    getOverview()
      .then((data) => {
        if (!cancelled) applyOverview(data)
      })
      .catch(() => {
        if (!cancelled) setBoardState("offline")
      })
    const stop = connectOverviewStream(
      (data) => {
        applyOverview(data)
        if (followRef.current) void refreshLogs()
        void refreshIncidents()
      },
      () => setBoardState("offline"),
    )
    return () => {
      cancelled = true
      stop()
    }
  }, [applyOverview, refreshIncidents, refreshLogs])

  useEffect(() => {
    void refreshLogs()
  }, [logService, followLatest, logPage, refreshLogs])

  useEffect(() => {
    void refreshIncidents()
  }, [filters, offset, refreshIncidents])

  function chooseService(name: string) {
    setLogService(name)
    setFollowLatest(true)
    setLogPage(1)
    setFilters((current) => ({ ...current, service: name }))
    setOffset(0)
  }

  function chooseFault(service: string, errorType: string) {
    setLogService(service)
    setFollowLatest(true)
    setLogPage(1)
    setFilters({ priority: "", service, query: errorType })
    setOffset(0)
  }

  function updateFilters(next: Partial<IncidentFilters>) {
    setFilters((current) => ({ ...current, ...next }))
    setOffset(0)
  }

  const worker = overview?.pipeline.status
  const workerLabel =
    boardState === "offline"
      ? "Board offline"
      : worker?.state === "running"
        ? "Worker running"
        : worker?.state === "failed"
          ? "Worker failed"
          : "Watching"

  return {
    overview,
    logs,
    logsError,
    incidents,
    incidentTotal,
    incidentLimit: INCIDENT_LIMIT,
    logService,
    setLogService,
    logLevel,
    setLogLevel,
    followLatest,
    setFollowLatest,
    logPage,
    setLogPage,
    filters,
    updateFilters,
    offset,
    setOffset,
    boardState,
    workerLabel,
    toast,
    showToast,
    chooseService,
    chooseFault,
    refreshIncidents,
    refreshOverview: async () => {
      applyOverview(await getOverview())
    },
  }
}
