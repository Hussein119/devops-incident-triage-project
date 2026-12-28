const statusEl = document.getElementById("status");
const providerEl = document.getElementById("provider");
const dryRunEl = document.getElementById("dry-run");
const tickEl = document.getElementById("tick");
const platesEl = document.getElementById("plates");
const activityEl = document.getElementById("activity");
const faultsEl = document.getElementById("faults");
const pagesEl = document.getElementById("pages");
const issuesEl = document.getElementById("issues");
const incidentsEl = document.getElementById("incidents");
const incidentCountEl = document.getElementById("incident-count");
const logViewEl = document.getElementById("log-view");
const logPageEl = document.getElementById("log-page");
const toastEl = document.getElementById("toast");
const drawerEl = document.getElementById("drawer");
const scrimEl = document.getElementById("scrim");
const askLogEl = document.getElementById("ask-log");
const approvalsEl = document.getElementById("approvals");

let logPage = -1;
let followLatest = true;
let incidentOffset = 0;
const incidentLimit = 10;
let incidentRows = [];
let selectedId = null;
let threadId = null;
let pendingApprovals = [];
let toastTimer = 0;

function setStatus(text, state) {
  statusEl.textContent = text;
  document.body.dataset.state = state || "idle";
}

function toast(message) {
  toastEl.hidden = false;
  toastEl.textContent = message;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { toastEl.hidden = true; }, 2400);
}

function safeLink(url) {
  return typeof url === "string" && url.startsWith("https://github.com/");
}

function empty(el, text, className) {
  el.replaceChildren();
  const node = document.createElement("div");
  node.className = className || "muted";
  node.textContent = text;
  el.appendChild(node);
}

function fillSelect(id, value) {
  document.getElementById(id).value = value || "";
}

function openDrawer(title) {
  document.getElementById("drawer-title").textContent = title;
  drawerEl.hidden = false;
  drawerEl.setAttribute("aria-hidden", "false");
  scrimEl.hidden = false;
  requestAnimationFrame(() => drawerEl.classList.add("open"));
  document.getElementById("form-corr").focus();
}

function closeDrawer() {
  drawerEl.classList.remove("open");
  scrimEl.hidden = true;
  setTimeout(() => {
    drawerEl.hidden = true;
    drawerEl.setAttribute("aria-hidden", "true");
  }, 180);
}

function resetForm() {
  document.getElementById("form-id").value = "";
  document.getElementById("form-corr").value = "";
  fillSelect("form-service", document.getElementById("log-service").value);
  fillSelect("form-kind", "business");
  fillSelect("form-priority", "low");
  document.getElementById("form-error").value = "";
  document.getElementById("form-runbook").value = "";
  document.getElementById("form-github").value = "";
  document.getElementById("form-message").value = "";
  document.getElementById("form-solution").value = "";
  document.getElementById("form-save").textContent = "Create incident";
}

function loadForm(row) {
  selectedId = row.id;
  document.getElementById("form-id").value = row.id;
  document.getElementById("form-corr").value = row.correlation_id || "";
  fillSelect("form-service", row.service);
  fillSelect("form-kind", row.kind);
  fillSelect("form-priority", row.priority);
  document.getElementById("form-error").value = row.error_type || "";
  document.getElementById("form-runbook").value = row.runbook || "";
  document.getElementById("form-github").value = row.github_url || "";
  document.getElementById("form-message").value = row.message || "";
  document.getElementById("form-solution").value = row.solution || "";
  document.getElementById("form-save").textContent = "Update incident";
  openDrawer(row.error_type || "Incident");
  renderIncidents(incidentRows);
}

function formPayload() {
  return {
    correlation_id: document.getElementById("form-corr").value.trim() || null,
    service: document.getElementById("form-service").value,
    kind: document.getElementById("form-kind").value,
    priority: document.getElementById("form-priority").value,
    error_type: document.getElementById("form-error").value.trim() || "Manual",
    runbook: document.getElementById("form-runbook").value.trim() || null,
    github_url: document.getElementById("form-github").value.trim() || null,
    message: document.getElementById("form-message").value,
    solution: document.getElementById("form-solution").value,
  };
}

function plateState(service, errors) {
  const hits = errors.filter((item) => item.service === service.name);
  if (hits.some((item) => item.kind === "exception") || (service.disk_used_pct || 0) > 90) return "fault";
  if (hits.length || (service.error_rate || 0) > 0.02) return "warn";
  return "ok";
}

function renderPlates(services, errors) {
  const current = document.getElementById("log-service").value;
  platesEl.replaceChildren();
  for (const service of services || []) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "plate " + plateState(service, errors || []);
    button.setAttribute("aria-pressed", service.name === current ? "true" : "false");
    const name = document.createElement("p");
    name.className = "plate-name";
    name.textContent = service.name;
    const meta = document.createElement("p");
    meta.className = "plate-meta";
    const replicas = service.replicas ?? "?";
    meta.textContent = (service.env || "unknown") + " · " + replicas + (replicas === 1 ? " replica" : " replicas");
    const stats = document.createElement("div");
    stats.className = "plate-stats";
    const bits = [
      "p95 " + (service.p95_ms ?? "—") + " ms",
      "errors " + Math.round((service.error_rate || 0) * 1000) / 10 + "%",
    ];
    if (service.disk_used_pct != null) bits.push("disk " + service.disk_used_pct + "%");
    const count = (errors || []).filter((item) => item.service === service.name).length;
    bits.push(count + (count === 1 ? " fault type" : " fault types"));
    for (const bit of bits) {
      const span = document.createElement("span");
      span.textContent = bit;
      stats.appendChild(span);
    }
    button.append(name, meta, stats);
    button.addEventListener("click", () => {
      document.getElementById("log-service").value = service.name;
      document.getElementById("filter-service").value = service.name;
      followLatest = true;
      document.getElementById("log-follow").checked = true;
      logPage = -1;
      incidentOffset = 0;
      refreshLogs();
      refreshIncidents();
      renderPlates(services, errors);
    });
    platesEl.appendChild(button);
  }
}

function renderActivity(events) {
  activityEl.replaceChildren();
  if (!(events || []).length) {
    empty(activityEl, "Background work will show here.", "tape-empty");
    return;
  }
  for (const event of events) {
    const line = document.createElement("div");
    line.className = "feed-item " + (event.kind || "");
    line.textContent = (event.ts || "") + "  " + (event.message || event.kind || "");
    activityEl.appendChild(line);
  }
  activityEl.scrollTop = activityEl.scrollHeight;
}

function renderFaults(groups) {
  faultsEl.replaceChildren();
  if (!(groups || []).length) {
    empty(faultsEl, "No grouped faults in the current logs.");
    return;
  }
  for (const group of groups) {
    const wrap = document.createElement("div");
    wrap.className = "fault-item";
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = group.service + " · " + group.error_type + " · " + group.count + " · " + group.kind;
    button.addEventListener("click", () => {
      document.getElementById("log-service").value = group.service;
      document.getElementById("filter-service").value = group.service;
      document.getElementById("filter-text").value = group.error_type;
      incidentOffset = 0;
      followLatest = true;
      logPage = -1;
      refreshLogs();
      refreshIncidents();
    });
    wrap.appendChild(button);
    faultsEl.appendChild(wrap);
  }
}

function renderPages(pages) {
  pagesEl.replaceChildren();
  if (!(pages || []).length) {
    empty(pagesEl, "No pages triaged yet.");
    return;
  }
  for (const page of pages) {
    const line = document.createElement("div");
    line.className = "issue";
    line.textContent = page.service + " page " + page.page + " · model " + (page.llm_called ? "called" : "skipped") + " · saved " + page.saved_rows;
    pagesEl.appendChild(line);
  }
}

function renderIssues(issues, dryRun) {
  issuesEl.replaceChildren();
  if (!(issues || []).length) {
    empty(issuesEl, dryRun ? "Dry-run is on. No issues sent yet." : "None yet.");
    return;
  }
  for (const issue of issues) {
    const line = document.createElement("div");
    line.className = "issue";
    const label = document.createElement("span");
    label.textContent = issue.title || (issue.service + " " + issue.error_type);
    line.appendChild(label);
    if (issue.not_sent || issue.status === "dry_run") {
      const note = document.createElement("span");
      note.className = "badge dry";
      note.textContent = "not sent";
      line.appendChild(note);
    } else if (safeLink(issue.issue_url)) {
      const a = document.createElement("a");
      a.href = issue.issue_url;
      a.textContent = "Open issue";
      a.target = "_blank";
      a.rel = "noopener";
      line.appendChild(document.createTextNode(" "));
      line.appendChild(a);
    }
    issuesEl.appendChild(line);
  }
}

function renderIncidents(rows) {
  incidentRows = rows || [];
  const shown = incidentRows;
  incidentsEl.replaceChildren();
  if (!shown.length) {
    const tr = document.createElement("tr");
    tr.className = "empty-row";
    const td = document.createElement("td");
    td.colSpan = 6;
    td.textContent = "No incidents match this view. Add one, or wait for the worker to save a page.";
    tr.appendChild(td);
    incidentsEl.appendChild(tr);
    return;
  }
  for (const row of shown) {
    const tr = document.createElement("tr");
    tr.dataset.row = "1";
    if (row.id === selectedId) tr.classList.add("active");
    [row.priority, row.service, row.error_type, row.correlation_id, row.solution].forEach((value, index) => {
      const td = document.createElement("td");
      td.textContent = value || "";
      if (index === 0) td.className = "priority " + (row.priority || "");
      if (index === 3) td.className = "mono";
      tr.appendChild(td);
    });
    const actions = document.createElement("td");
    const edit = document.createElement("button");
    edit.type = "button";
    edit.textContent = "Edit";
    edit.onclick = (event) => { event.stopPropagation(); loadForm(row); };
    const del = document.createElement("button");
    del.type = "button";
    del.className = "danger";
    del.textContent = "Delete";
    del.onclick = async (event) => {
      event.stopPropagation();
      if (!window.confirm("Delete incident " + (row.correlation_id || row.id) + "?")) return;
      const response = await fetch("/incidents/id/" + row.id, { method: "DELETE" });
      if (!response.ok) {
        toast("Could not delete that incident.");
        return;
      }
      toast("Incident deleted.");
      if (selectedId === row.id) {
        selectedId = null;
        closeDrawer();
      }
      refreshIncidents();
    };
    actions.append(edit, del);
    tr.appendChild(actions);
    tr.addEventListener("click", () => loadForm(row));
    incidentsEl.appendChild(tr);
  }
}

function renderLogs(payload) {
  const level = document.getElementById("log-level").value;
  logViewEl.replaceChildren();
  const events = (payload.events || []).filter((event) => !level || event.level === level);
  if (!events.length) {
    empty(logViewEl, "No log events on this page yet.", "tape-empty");
  } else {
    for (const event of events) {
      const line = document.createElement("div");
      const kind = (event.level || "").toLowerCase();
      line.className = "log-line " + (kind === "error" ? "error" : kind === "warn" ? "warn" : "");
      const head = document.createElement("div");
      head.textContent = [event.ts || "", event.level || "", event.error_type || ""].filter(Boolean).join("  ");
      const msg = document.createElement("div");
      msg.className = "msg";
      msg.textContent = event.message || event.raw || "";
      line.append(head, msg);
      if (event.stack) {
        const stack = document.createElement("span");
        stack.className = "stack";
        stack.textContent = event.stack;
        line.appendChild(stack);
      }
      logViewEl.appendChild(line);
    }
  }
  logPage = payload.page || 1;
  logPageEl.textContent = "Page " + logPage + " / " + (payload.pages || 1) + " · " + (payload.total || 0) + " events";
  document.getElementById("log-prev").disabled = logPage <= 1;
  document.getElementById("log-next").disabled = logPage >= (payload.pages || 1);
}

function applyOverview(data) {
  providerEl.textContent = "Provider: " + (data.provider || "unknown");
  dryRunEl.textContent = data.dry_run ? "GitHub dry-run is on" : "GitHub issues will be sent";
  const pipe = (data.pipeline && data.pipeline.status) || {};
  const state = pipe.state === "running" ? "running" : pipe.state === "failed" ? "failed" : "idle";
  setStatus(pipe.state === "running" ? "Worker running" : pipe.state === "failed" ? "Worker failed" : "Watching", state);
  tickEl.textContent = pipe.last_log_tick ? "Last log tick: " + pipe.last_log_tick : "Waiting for the first log tick";
  renderPlates(data.services, data.errors);
  renderActivity(data.pipeline && data.pipeline.events);
  renderFaults(data.errors);
  renderPages(data.pipeline && data.pipeline.pages);
  renderIssues(data.issues, data.dry_run);
  const counts = data.incidents || {};
  incidentCountEl.textContent = (counts.high || 0) + " high · " + (counts.mid || 0) + " mid · " + (counts.low || 0) + " low · " + (counts.total || 0) + " stored";
}

async function refreshOverview() {
  const response = await fetch("/overview");
  if (!response.ok) throw new Error("overview");
  applyOverview(await response.json());
}

async function refreshLogs() {
  const service = document.getElementById("log-service").value;
  const page = followLatest ? -1 : Math.max(1, logPage);
  const response = await fetch("/logs?service=" + encodeURIComponent(service) + "&page=" + page);
  if (!response.ok) {
    empty(logViewEl, "Could not load logs for " + service + ".", "tape-empty");
    return;
  }
  renderLogs(await response.json());
}

async function refreshIncidents() {
  const params = new URLSearchParams({ limit: String(incidentLimit), offset: String(incidentOffset) });
  const priority = document.getElementById("filter-priority").value;
  const service = document.getElementById("filter-service").value;
  const query = document.getElementById("filter-text").value.trim();
  if (priority) params.set("priority", priority);
  if (service) params.set("service", service);
  if (query) params.set("q", query);
  const response = await fetch("/incidents?" + params.toString());
  if (!response.ok) {
    toast("Could not load saved incidents.");
    return;
  }
  const payload = await response.json();
  renderIncidents(payload.items || []);
  document.getElementById("page-prev").disabled = incidentOffset <= 0;
  document.getElementById("page-next").disabled = incidentOffset + incidentLimit >= (payload.total || 0);
}

async function refreshAll() {
  try {
    await Promise.all([refreshOverview(), refreshLogs(), refreshIncidents()]);
  } catch (_error) {
    setStatus("Board offline", "failed");
  }
}

function connectStream() {
  const source = new EventSource("/pipeline/stream");
  source.onmessage = (event) => {
    applyOverview(JSON.parse(event.data));
    if (followLatest) refreshLogs();
    refreshIncidents();
  };
  source.onerror = () => {
    source.close();
    setTimeout(connectStream, 4000);
  };
}

function addAsk(text) {
  if (askLogEl.dataset.empty === "1") {
    askLogEl.replaceChildren();
    askLogEl.dataset.empty = "0";
  }
  const line = document.createElement("div");
  line.textContent = text;
  askLogEl.appendChild(line);
  askLogEl.scrollTop = askLogEl.scrollHeight;
}

async function readChatStream(response) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const parts = buffer.split("\n\n");
    buffer = parts.pop();
    for (const part of parts) {
      const lines = part.split("\n");
      let event = "message";
      let data = "";
      for (const line of lines) {
        if (line.startsWith("event: ")) event = line.slice(7);
        if (line.startsWith("data: ")) data += line.slice(6);
      }
      if (!data) continue;
      let payload = data;
      try { payload = JSON.parse(data); } catch (_error) { payload = data; }
      if (event === "thread" && payload.thread_id) threadId = payload.thread_id;
      if (event === "answer" && payload.text) addAsk(payload.text);
      if (event === "tool_requested") addAsk("Tool: " + (payload.name || "call"));
      if (event === "tool_finished") addAsk((payload.ok ? "Done: " : "Failed: ") + (payload.name || "tool"));
      if (event === "approval") showApprovals(payload);
      if (event === "error") addAsk(typeof payload === "string" ? payload : "The agent failed.");
    }
  }
}

function showApprovals(payload) {
  approvalsEl.replaceChildren();
  pendingApprovals = (payload && payload.action_requests) || [];
  if (!pendingApprovals.length) {
    approvalsEl.hidden = true;
    return;
  }
  approvalsEl.hidden = false;
  pendingApprovals.forEach((action, index) => {
    const wrap = document.createElement("div");
    wrap.textContent = (action.name || "action") + " needs approval";
    const yes = document.createElement("button");
    yes.type = "button";
    yes.textContent = "Approve";
    yes.onclick = () => decide(index, "approve");
    const no = document.createElement("button");
    no.type = "button";
    no.textContent = "Reject";
    no.onclick = () => decide(index, "reject");
    wrap.append(yes, no);
    approvalsEl.appendChild(wrap);
  });
}

async function decide(index, decision) {
  const decisions = pendingApprovals.map((_item, i) => ({ decision: i === index ? decision : "reject" }));
  const response = await fetch("/threads/" + threadId + "/approval/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decisions }),
  });
  showApprovals(null);
  await readChatStream(response);
}

document.getElementById("log-service").addEventListener("change", () => {
  followLatest = true;
  document.getElementById("log-follow").checked = true;
  logPage = -1;
  refreshLogs();
});
document.getElementById("log-level").addEventListener("change", refreshLogs);
document.getElementById("log-follow").addEventListener("change", (event) => {
  followLatest = event.target.checked;
  if (followLatest) {
    logPage = -1;
    refreshLogs();
  }
});
document.getElementById("log-prev").addEventListener("click", () => {
  followLatest = false;
  document.getElementById("log-follow").checked = false;
  logPage = Math.max(1, logPage - 1);
  refreshLogs();
});
document.getElementById("log-next").addEventListener("click", () => {
  followLatest = false;
  document.getElementById("log-follow").checked = false;
  logPage += 1;
  refreshLogs();
});
document.getElementById("filter-priority").addEventListener("change", () => { incidentOffset = 0; refreshIncidents(); });
document.getElementById("filter-service").addEventListener("change", () => { incidentOffset = 0; refreshIncidents(); });
document.getElementById("filter-text").addEventListener("input", () => { incidentOffset = 0; refreshIncidents(); });
document.getElementById("page-prev").addEventListener("click", () => {
  incidentOffset = Math.max(0, incidentOffset - incidentLimit);
  refreshIncidents();
});
document.getElementById("page-next").addEventListener("click", () => {
  incidentOffset += incidentLimit;
  refreshIncidents();
});
document.getElementById("new-incident").addEventListener("click", () => {
  selectedId = null;
  resetForm();
  openDrawer("New incident");
});
document.getElementById("form-close").addEventListener("click", closeDrawer);
scrimEl.addEventListener("click", closeDrawer);
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && !drawerEl.hidden) closeDrawer();
});
document.getElementById("incident-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const id = document.getElementById("form-id").value;
  const payload = formPayload();
  const response = await fetch(id ? "/incidents/id/" + id : "/incidents", {
    method: id ? "PUT" : "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    toast("Could not save that incident.");
    return;
  }
  toast(id ? "Incident updated." : "Incident created.");
  closeDrawer();
  if (payload.correlation_id) {
    document.getElementById("filter-text").value = payload.correlation_id;
    document.getElementById("filter-priority").value = "";
    incidentOffset = 0;
  }
  refreshIncidents();
  refreshOverview();
});
document.getElementById("ask").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = document.getElementById("ask-message");
  const message = input.value.trim();
  if (!message) return;
  addAsk("You: " + message);
  input.value = "";
  const response = await fetch("/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ message, thread_id: threadId }),
  });
  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    addAsk(err.detail || "The agent could not take that question.");
    return;
  }
  await readChatStream(response);
});

askLogEl.dataset.empty = "1";
empty(askLogEl, "Answers will land here.", "muted");
refreshAll();
connectStream();
