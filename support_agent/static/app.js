// Review console. Customer emails are untrusted, so every value goes through esc().
const $ = (sel) => document.querySelector(sel);
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const label = (s) => String(s ?? "").replace(/_/g, " ");

const STATUS_LABEL = {
  new: "New", processing: "Working", ready: "Ready", escalated: "Needs person", error: "Error",
  sent: "Sent", no_reply: "No reply", dismissed: "Dismissed",
};
const FILTERS = [
  ["all", "All"], ["new", "New"], ["ready", "Ready"], ["escalated", "Needs person"], ["sent", "Sent"], ["no_reply", "No reply"],
];

const state = { tickets: [], filter: "all", selected: null, busy: false };

async function api(path, opts = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...opts });
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail || msg; } catch { /* keep status text */ }
    throw new Error(msg);
  }
  return res.json();
}

// ---------------------------------------------------------------- rendering

function renderBadges(stats) {
  const engine = stats.engine === "offline"
    ? `<span class="badge offline" title="Rule-based placeholder, not AI">Offline rules (no Claude)</span>`
    : `<span class="badge live">Claude · ${esc(stats.model)}</span>`;
  const store = stats.store === "shopify"
    ? `<span class="badge live">Shopify live</span>`
    : `<span class="badge">Demo store data</span>`;
  $("#badges").innerHTML = engine + store;
}

function renderStats(stats) {
  const s = stats.by_status || {};
  const cards = [
    ["Inbox", stats.total],
    ["Ready to approve", s.ready || 0],
    ["Needs a person", (s.escalated || 0) + (s.error || 0)],
    ["Sent", `${stats.sent}${stats.sent ? ` <small>(${stats.sent_unedited} unedited)</small>` : ""}`],
    ["Avg agent time", stats.avg_agent_seconds != null ? `${stats.avg_agent_seconds}s` : "-"],
    ["Est. model cost", stats.total_cost_usd != null ? `$${stats.total_cost_usd.toFixed(3)}` : "-"],
  ];
  $("#stats").innerHTML = cards.map(([k, v]) => `<div class="stat"><div class="k">${k}</div><div class="v">${v}</div></div>`).join("");
}

function renderFilters() {
  const counts = state.tickets.reduce((acc, t) => ({ ...acc, [t.status]: (acc[t.status] || 0) + 1 }), {});
  $("#filters").innerHTML = FILTERS.map(([key, name]) => {
    const n = key === "all" ? state.tickets.length : counts[key] || 0;
    return `<button class="chip ${state.filter === key ? "active" : ""}" data-filter="${key}">${name} ${n}</button>`;
  }).join("");
}

function statusPill(status) {
  const spinner = status === "processing" ? '<span class="spin"></span> ' : "";
  return `<span class="status ${esc(status)}">${spinner}${STATUS_LABEL[status] || esc(status)}</span>`;
}

function renderList() {
  const list = state.tickets.filter((t) => state.filter === "all" || t.status === state.filter);
  $("#ticket-list").innerHTML = list.map((t) => `
    <li class="${t.id === state.selected ? "active" : ""}">
      <button data-id="${esc(t.id)}">
        <div class="t-row"><span class="t-from">${esc(t.from_name)}</span>${statusPill(t.status)}</div>
        <div class="t-subj">${esc(t.subject)}</div>
      </button>
    </li>`).join("") || `<li class="empty">Nothing here.</li>`;
}

function renderTrace(trace) {
  if (!trace?.length) return `<p class="hint">No tool calls.</p>`;
  return `<ol class="trace">${trace.map((c) => `
    <li><details>
      <summary><span class="tool">${esc(c.name)}</span><span class="args">${esc(JSON.stringify(c.input))}</span>
        ${c.denied ? '<span class="denied">BLOCKED: not this customer\'s order</span>' : ""}</summary>
      <pre>${esc(JSON.stringify(c.output, null, 2))}</pre>
    </details></li>`).join("")}</ol>`;
}

function renderDetail(t) {
  const d = t.decision;
  let html = `
    <div class="email-head">
      <h2>${esc(t.subject)}</h2>
      <div class="email-meta">${esc(t.from_name)} &lt;${esc(t.from_email)}&gt; · ${esc(t.received_at)} · ${esc(t.id)}</div>
    </div>
    <div class="email-body">${esc(t.body)}</div>`;

  if (t.status === "new") {
    html += `<div class="review-actions"><button class="btn primary" data-process="${esc(t.id)}">Run agent on this email</button></div>`;
  }
  if (t.error) html += `<div class="section-title">Error</div><div class="error-box">${esc(t.error)}</div>`;
  if (d) {
    html += `
      <div class="section-title">Agent decision</div>
      <div class="facts">
        <div class="fact"><div class="k">Category</div><div class="v">${esc(label(d.category))}</div></div>
        <div class="fact"><div class="k">Priority</div><div class="v">${esc(d.priority)}</div></div>
        <div class="fact"><div class="k">Sentiment</div><div class="v">${esc(d.sentiment)}</div></div>
        <div class="fact"><div class="k">Order</div><div class="v">${d.order_number ? "#" + esc(d.order_number) : "-"}</div></div>
        <div class="fact"><div class="k">Confidence</div><div class="v">${Math.round(d.confidence * 100)}%</div></div>
      </div>
      <p><b>Summary:</b> ${esc(d.summary)}</p>`;
    if (d.proposed_actions?.length) {
      html += `<div class="section-title">Proposed actions (human does these)</div><ul class="actions-list">${d.proposed_actions.map((a) =>
        `<li><b>${esc(label(a.type))}</b>${a.amount_usd != null ? ` · $${Number(a.amount_usd).toFixed(2)}` : ""}${a.details ? ` · ${esc(a.details)}` : ""}</li>`).join("")}</ul>`;
    }
  }
  if (t.trace?.length || d) {
    html += `<div class="section-title">Shopify lookups by the agent</div>${renderTrace(t.trace)}`;
  }
  if (t.usage && t.engine === "claude") {
    const u = t.usage;
    html += `<p class="usage">${esc(u.model || "")} · ${u.api_calls} API calls · ${u.input_tokens + u.cache_read_input_tokens + u.cache_creation_input_tokens} input / ${u.output_tokens} output tokens (${u.cache_read_input_tokens} from cache) · ${t.duration_s}s${u.estimated_cost_usd != null ? ` · ~$${u.estimated_cost_usd.toFixed(4)}` : ""}</p>`;
  } else if (t.engine === "offline-rules") {
    html += `<p class="usage">Handled by offline keyword rules (placeholder, no AI).</p>`;
  }
  $("#detail").innerHTML = html;
}

function renderReview(t) {
  const d = t.decision;
  const g = t.guardrails;
  if (!d || !g) { $("#review").innerHTML = `<div class="empty">The review card appears after the agent runs.</div>`; return; }

  const flags = g.flags.length
    ? g.flags.map((f) => `<div class="flag ${esc(f.severity)}"><b>${esc(label(f.code))}</b><span>${esc(f.message)}</span></div>`).join("")
    : `<div class="flag ok"><b>All clear</b><span>No guardrail flags.</span></div>`;
  const routeName = { support: "Support", sales: "Sales team", manager: "Manager review" }[g.route];
  const headline = { ready: "Ready for approval", escalated: "Needs a person", no_reply: "No reply needed" }[g.status] || STATUS_LABEL[t.status];

  let html = `
    <div class="section-title">Slack review card</div>
    <div class="slack">
      <div class="app"><i></i> Support Agent · #support-review</div>
      <div class="headline">${esc(headline)}</div>
      <div class="grid">
        <div><span>Route</span>${esc(routeName)}</div>
        <div><span>Category</span>${esc(label(d.category))} · ${esc(d.priority)}</div>
      </div>
    </div>
    <div class="section-title">Guardrails</div>
    <div class="flags">${flags}</div>`;

  if (t.status === "sent") {
    html += `<div class="section-title">Sent reply ${t.final_reply.trim() !== d.draft_reply.trim() ? "(edited by reviewer)" : "(unedited)"}</div>
      <div class="sent-box">${esc(t.final_reply)}</div>
      <p class="usage">Sent via ${esc(t.sent_via || "")} by ${esc(t.approved_by)}.</p>`;
  } else if (t.status === "ready" || t.status === "escalated") {
    html += `
      <div class="section-title">Draft reply (editable)</div>
      <textarea id="draft" aria-label="Draft reply">${esc(d.draft_reply)}</textarea>
      <div class="review-actions">
        <button class="btn primary" data-approve="${esc(t.id)}">${t.status === "escalated" ? "Approve anyway & send" : "Approve & send"}</button>
        <button class="btn danger" data-dismiss="${esc(t.id)}">Dismiss</button>
      </div>`;
  } else if (t.status === "no_reply") {
    html += `<p class="hint">Classified as spam. Logged, no reply sent.</p>`;
  }
  $("#review").innerHTML = html;
}

function renderSelected() {
  const t = state.tickets.find((x) => x.id === state.selected);
  if (!t) {
    $("#detail").innerHTML = `<div class="empty">Pick a ticket, or press <b>Run agent on inbox</b>.</div>`;
    $("#review").innerHTML = "";
    return;
  }
  renderDetail(t);
  renderReview(t);
}

async function refresh() {
  const [tickets, stats] = await Promise.all([api("/api/tickets"), api("/api/stats")]);
  state.tickets = tickets;
  renderBadges(stats);
  renderStats(stats);
  renderFilters();
  renderList();
  renderSelected();
}

async function renderLog() {
  const rows = await api("/api/log");
  if (!rows.length) { $("#log-table").innerHTML = `<tr><td class="empty">No rows yet. Approve, dismiss or skip a ticket.</td></tr>`; return; }
  const cols = Object.keys(rows[0]);
  $("#log-table").innerHTML = `<thead><tr>${cols.map((c) => `<th>${esc(label(c))}</th>`).join("")}</tr></thead>
    <tbody>${rows.map((r) => `<tr>${cols.map((c) => `<td class="${c === "summary" ? "wrap" : ""}">${esc(r[c])}</td>`).join("")}</tr>`).join("")}</tbody>`;
}

// tiny, safe Markdown subset for the digest: headings, bullets, bold
function md(text) {
  return esc(text).split("\n").map((line) => {
    const bold = (s) => s.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
    if (/^#{1,4}\s/.test(line)) return `<h3>${bold(line.replace(/^#+\s/, ""))}</h3>`;
    if (/^\s*[-*]\s/.test(line)) return `<div>• ${bold(line.replace(/^\s*[-*]\s/, ""))}</div>`;
    if (/^\s*\d+\.\s/.test(line)) return `<div>${bold(line)}</div>`;
    return line.trim() ? `<p>${bold(line)}</p>` : "";
  }).join("");
}

// ---------------------------------------------------------------- actions

function select(id) {
  state.selected = id;
  history.replaceState(null, "", `#ticket=${encodeURIComponent(id)}`);
  renderList();
  renderSelected();
}

async function processOne(id) {
  const t = state.tickets.find((x) => x.id === id);
  if (t) { t.status = "processing"; renderList(); renderFilters(); if (state.selected === id) renderSelected(); }
  try { await api(`/api/tickets/${encodeURIComponent(id)}/process`, { method: "POST" }); }
  catch (e) { alert(`Agent failed on ${id}: ${e.message}`); }
  await refresh();
}

async function runAll() {
  if (state.busy) return;
  state.busy = true;
  const btn = $("#run-all");
  btn.disabled = true;
  try {
    const queue = state.tickets.filter((t) => t.status === "new" || t.status === "error").map((t) => t.id);
    for (let i = 0; i < queue.length; i++) {
      btn.textContent = `Working ${i + 1}/${queue.length}…`;
      if (!state.selected) select(queue[i]);
      await processOne(queue[i]);
    }
  } finally {
    state.busy = false;
    btn.disabled = false;
    btn.textContent = "Run agent on inbox";
  }
}

document.addEventListener("click", async (ev) => {
  const el = ev.target.closest("button");
  if (!el) return;
  if (el.dataset.id) return select(el.dataset.id);
  if (el.dataset.filter) { state.filter = el.dataset.filter; renderFilters(); renderList(); return; }
  if (el.dataset.process) { el.disabled = true; return processOne(el.dataset.process); }
  if (el.dataset.approve) {
    el.disabled = true;
    try {
      await api(`/api/tickets/${encodeURIComponent(el.dataset.approve)}/approve`, {
        method: "POST", body: JSON.stringify({ reply: $("#draft").value, approver: "reviewer" }),
      });
    } catch (e) { alert(e.message); }
    return refresh();
  }
  if (el.dataset.dismiss) {
    await api(`/api/tickets/${encodeURIComponent(el.dataset.dismiss)}/dismiss`, { method: "POST" });
    return refresh();
  }
  if (el.dataset.view) {
    document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("active", t === el));
    $("#queue-view").hidden = el.dataset.view !== "queue";
    $("#log-view").hidden = el.dataset.view !== "log";
    if (el.dataset.view === "log") renderLog();
  }
});

$("#run-all").addEventListener("click", runAll);
$("#reset-btn").addEventListener("click", async () => {
  if (!confirm("Restore the demo inbox and clear the log?")) return;
  await api("/api/reset", { method: "POST" });
  state.selected = null;
  history.replaceState(null, "", location.pathname);
  await refresh();
});
$("#digest-btn").addEventListener("click", async () => {
  const dlg = $("#digest-dialog");
  $("#digest-engine").textContent = "Writing…";
  $("#digest-body").innerHTML = "";
  dlg.showModal();
  try {
    const out = await api("/api/digest", { method: "POST" });
    $("#digest-engine").textContent = `Written by ${out.engine}`;
    $("#digest-body").innerHTML = md(out.markdown);
  } catch (e) { $("#digest-engine").textContent = e.message; }
});
$("#digest-close").addEventListener("click", () => $("#digest-dialog").close());

const ticketFromHash = () => new URLSearchParams(location.hash.slice(1)).get("ticket");
window.addEventListener("hashchange", () => {
  const id = ticketFromHash();
  if (id && id !== state.selected) select(id);
});
state.selected = ticketFromHash();
refresh();
