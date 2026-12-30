/* ResearchForge AI — Modular Multi-Page Research Workspace SPA (Phase 10.2.7) */
const PRIMARY_LABELS = ["SUPPORTED", "CONTRADICTED", "INSUFFICIENT_EVIDENCE"];
const SECONDARY_LABELS = ["IRRELEVANT_DOCUMENT", "AMBIGUOUS", "NEEDS_EXPERT_REVIEW", "SKIP"];
const ALL_LABELS = [...PRIMARY_LABELS, ...SECONDARY_LABELS];

const state = {
  route: "home",
  ann: { items: [], idx: 0, label: null, sents: new Set(), filter: "all", search: "", pilot: false, strategy: "sequential", openedAt: Date.now(), stats: {}, assist: null },
  exp: { items: [], datasets: [], models: [], dataset: "", model: "", search: "", compare: new Set() },
};

const $ = (sel) => document.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (v, d = 4) => (v == null || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(d));
async function api(url, opts) { const r = await fetch(url, opts); const j = await r.json(); if (!r.ok) throw new Error(j.error || `HTTP ${r.status}`); return j; }

function applyTheme(t) { document.documentElement.dataset.theme = t; localStorage.setItem("rf_theme", t); }
applyTheme(localStorage.getItem("rf_theme") || "dark");

const ROUTE_TITLES = { home: "Home", research: "Research Memory", experiments: "Experiments", models: "Model Registry", annotation: "Evidence Review", datasets: "Datasets", graph: "Knowledge Graph", settings: "Sandbox & Settings" };

function go(route) {
  state.route = route;
  document.querySelectorAll(".nav-item").forEach((b) => b.classList.toggle("active", b.dataset.route === route));
  $("#crumb").textContent = ROUTE_TITLES[route] || route;
  $("#app").classList.remove("focus-mode");
  renderRoute();
}

async function renderRoute() {
  const view = $("#view");
  try {
    if (state.route === "home") await renderHome(view);
    else if (state.route === "annotation") await renderAnnotation(view);
    else if (state.route === "experiments") await renderExperiments(view);
    else if (state.route === "models") await renderModels(view);
    else if (state.route === "datasets") await renderDatasets(view);
    else if (state.route === "research") await renderMemory(view);
    else if (state.route === "graph") await renderGraph(view);
    else if (state.route === "settings") await renderSettings(view);
  } catch (err) {
    view.innerHTML = `<div class="card"><span class="badge err">API Error</span><p>${esc(err.message)}</p></div>`;
  }
}

async function renderHome(view) {
  const ov = await api("/api/v1/overview");
  const c = ov.counts || {};
  const sb = ov.sandbox || {};
  $("#sb-dot").classList.toggle("off", !sb.ready);
  $("#sb-label").textContent = sb.ready ? "Sandbox ready" : "Sandbox offline";
  view.innerHTML = `
    <div class="home-hero">
      <h1>What would you like to investigate?</h1>
      <p>${esc(ov.mode_notice)}</p>
      <div class="composer">
        <input id="home-q" placeholder="Search experiments, models, research memory, or open evidence review…" />
        <button class="btn primary" id="home-go">Search</button>
      </div>
      <div class="chips">
        <button class="btn" data-nav="annotation">Verify Evidence (${ov.annotation.remaining_count ?? 303} left)</button>
        <button class="btn" data-nav="experiments">Inspect Experiments (${c.experiment_runs_v5 ?? 0})</button>
        <button class="btn" data-nav="models">Model Registry (${c.model_registry_entries ?? 0})</button>
        <button class="btn" data-nav="graph">Knowledge Graph</button>
      </div>
    </div>
    <div class="grid-4" style="margin-bottom:16px">
      <div class="card"><div class="stat-lbl">Verified Experiment Runs</div><div class="stat-num">${c.experiment_runs_v5 ?? 0}</div></div>
      <div class="card"><div class="stat-lbl">Evidence Review Progress</div><div class="stat-num">${ov.annotation.reviewed_count ?? 0}/${ov.annotation.total_queue ?? 304}</div></div>
      <div class="card"><div class="stat-lbl">Registered / Promoted Models</div><div class="stat-num">${c.model_registry_entries ?? 0} / 0</div></div>
      <div class="card"><div class="stat-lbl">Research Memory Records</div><div class="stat-num">${c.memory_records ?? 0}</div></div>
    </div>
    <div class="grid-2">
      <div class="card">
        <div class="between" style="margin-bottom:10px"><b>Recent Experiments</b><button class="btn" data-nav="experiments">View all</button></div>
        <table><thead><tr><th>Dataset</th><th>Algorithm</th><th>Seed</th><th>Status</th></tr></thead><tbody>
        ${(ov.recent_experiments || []).map((r) => `<tr><td>${esc(r.dataset_id)}</td><td class="mono">${esc(r.model_id)}</td><td class="mono">${esc(r.seed)}</td><td><span class="badge ${r.status === "COMPLETED" ? "ok" : "warn"}">${esc(r.status)}</span></td></tr>`).join("")}
        </tbody></table>
      </div>
      <div class="card">
        <div class="between" style="margin-bottom:10px"><b>Registered Artifacts</b><button class="btn" data-nav="models">Inspect</button></div>
        <table><thead><tr><th>Model</th><th>Version</th><th>Status</th></tr></thead><tbody>
        ${(ov.models || []).map((m) => `<tr><td class="mono">${esc(m.model_family)}</td><td class="mono">${esc(m.version)}</td><td><span class="badge ${m.status === "REJECTED" ? "err" : "accent"}">${esc(m.status)}</span></td></tr>`).join("")}
        </tbody></table>
      </div>
    </div>`;
  view.querySelectorAll("[data-nav]").forEach((b) => b.onclick = () => go(b.dataset.nav));
  $("#home-go").onclick = () => { const q = $("#home-q").value.trim(); if (q) { state.exp.search = q; go("experiments"); } };
  $("#home-q").onkeydown = (e) => { if (e.key === "Enter") $("#home-go").click(); };
}

async function renderAnnotation(view) {
  const a = state.ann;
  const qs = new URLSearchParams({ filter: a.filter, search: a.search, pilot: a.pilot ? "1" : "0", strategy: a.strategy });
  const data = await api(`/api/v1/annotations/queue?${qs}`);
  a.items = data.items; a.stats = data.stats || {};
  if (a.idx >= a.items.length) a.idx = 0;
  drawAnnotation(view);
}

function drawAnnotation(view) {
  const a = state.ann;
  const it = a.items[a.idx];
  a.openedAt = Date.now();
  const s = a.stats;
  view.innerHTML = `
    <div class="between" style="margin-bottom:12px;flex-wrap:wrap">
      <div class="row">
        <select class="input" id="ann-flt">
          ${["all", "unreviewed", "reviewed", "flagged", "expert", "skipped"].map((f) => `<option value="${f}" ${a.filter === f ? "selected" : ""}>${f[0].toUpperCase() + f.slice(1)}</option>`).join("")}
        </select>
        <select class="input" id="ann-strat">
          ${["sequential", "difficult_first", "shortest_first", "stratified", "random_seeded"].map((st) => `<option value="${st}" ${a.strategy === st ? "selected" : ""}>${st.replace("_", " ")}</option>`).join("")}
        </select>
        <input class="input" id="ann-search" placeholder="Search claim / title…" value="${esc(a.search)}" />
        <label class="muted" style="font-size:12px"><input type="checkbox" id="ann-pilot" ${a.pilot ? "checked" : ""} /> Pilot (30)</label>
      </div>
      <div class="row">
        <span class="badge ok">${s.reviewed_count ?? 0}/${s.total_queue ?? 304} reviewed</span>
        <span class="badge warn">Blind Mode</span>
        <button class="btn" id="ann-prev">[ Prev</button>
        <span class="mono">${a.items.length ? a.idx + 1 : 0}/${a.items.length}</span>
        <button class="btn" id="ann-next">Next ]</button>
        <button class="btn" id="ann-focus">Focus</button>
      </div>
    </div>
    <div class="prog" style="margin-bottom:14px"><div style="width:${s.completion_pct ?? 0}%"></div></div>
    ${!it ? `<div class="card muted">No matching annotation records.</div>` : `
    <div class="ann-wrap">
      <div class="ann-read">
        <div class="row between"><span class="badge accent">Scientific Claim</span><span class="mono muted">${esc(it.record_id)}</span></div>
        <div class="ann-claim">${esc(it.claim_text)}</div>
        <div class="ann-divider"></div>
        <div class="row between"><span class="badge">Evidence Abstract</span><span class="mono muted">doc_id=${esc(it.document_id)}</span></div>
        <div class="ann-title">${esc(it.title || "(Untitled abstract)")}</div>
        <div id="ann-sents">
          ${it.sentences.map((tx, si) => `<div class="ann-sent ${a.sents.has(si) ? "selected" : ""} ${a.assist && a.assist.relevant_sentence_ids.includes(si) ? "assisted" : ""}" data-si="${si}"><span class="snum">[${si}]</span>${esc(tx)}</div>`).join("")}
        </div>
        ${a.assist ? `<div class="ann-divider"></div><div class="card" style="background:var(--surface-2)"><div class="row" style="margin-bottom:6px"><span class="badge warn">Mode B · Assisted v${esc(a.assist.assistance_version)}</span><span class="badge">Priority: ${esc(a.assist.review_priority)}</span></div><div style="font-size:12.5px">${esc(a.assist.explanation)}</div><div class="muted" style="font-size:12px;margin-top:4px">Matched: ${esc((a.assist.matched_terms || []).slice(0, 14).join(", ") || "none")} · Missing: ${esc((a.assist.missing_concepts || []).slice(0, 12).join(", ") || "none")}</div><div class="muted" style="font-size:12px">Numbers agree: ${esc((a.assist.numerical_agreements || []).join(", ") || "none")} · disc: ${esc((a.assist.numerical_discrepancies || []).join(", ") || "none")}</div><div class="muted" style="font-size:11.5px;margin-top:4px"><i>${esc(a.assist.limitations)}</i></div></div>` : ""}
      </div>
      <div class="ann-side">
        <div class="between"><b style="font-size:13px">Decision</b><span class="badge ${it.review_status === "REVIEWED" ? "ok" : ""}">${esc(it.review_status)}</span></div>
        <div class="lbl-grid">
          ${ALL_LABELS.map((l, i) => `<button class="lbl-btn ${a.label === l ? "active" : ""}" data-lbl="${l}"><span>${l.replace(/_/g, " ")}</span><span class="mono muted">${i + 1}</span></button>`).join("")}
        </div>
        <div class="muted" style="font-size:12px">Selected sentences: <span class="mono">${[...a.sents].sort((x, y) => x - y).join(", ") || "none"}</span></div>
        <label class="muted" style="font-size:12px">Rationale (required for Supported / Contradicted)</label>
        <textarea id="ann-rat" placeholder="Cite sentence numbers and explain your judgment…"></textarea>
        <label class="muted" style="font-size:12px">Confidence: <b id="ann-cv">3</b>/5 <input type="range" id="ann-conf" min="1" max="5" value="3" /></label>
        <button class="btn" id="ann-assist-btn">${a.assist ? "Hide Assistance" : "Reveal Assistance (Mode B)"}</button>
        <button class="btn primary" id="ann-save">Save &amp; Next (Ctrl+Enter)</button>
        <div id="ann-msg" style="font-size:12px"></div>
        ${it.latest_annotation ? `<div class="muted" style="font-size:11.5px">Prior rev #${it.latest_annotation.revision_number}: ${esc(it.latest_annotation.assigned_label)}</div>` : `<div class="muted" style="font-size:11.5px">Blind review — no prior human annotation.</div>`}
      </div>
    </div>`}`;

  $("#ann-flt").onchange = (e) => { a.filter = e.target.value; a.idx = 0; a.label = null; a.sents.clear(); a.assist = null; renderAnnotation(view); };
  $("#ann-strat").onchange = (e) => { a.strategy = e.target.value; a.idx = 0; a.assist = null; renderAnnotation(view); };
  $("#ann-pilot").onchange = (e) => { a.pilot = e.target.checked; a.idx = 0; a.assist = null; renderAnnotation(view); };
  $("#ann-search").oninput = (e) => { a.search = e.target.value; a.idx = 0; renderAnnotation(view); };
  $("#ann-prev").onclick = () => { if (a.idx > 0) { a.idx--; a.label = null; a.sents.clear(); a.assist = null; drawAnnotation(view); } };
  $("#ann-next").onclick = () => { if (a.idx < a.items.length - 1) { a.idx++; a.label = null; a.sents.clear(); a.assist = null; drawAnnotation(view); } };
  $("#ann-focus").onclick = () => $("#app").classList.toggle("focus-mode");
  if (!it) return;
  $("#ann-conf").oninput = (e) => { $("#ann-cv").textContent = e.target.value; };
  view.querySelectorAll(".ann-sent").forEach((el) => el.onclick = () => { const si = Number(el.dataset.si); a.sents.has(si) ? a.sents.delete(si) : a.sents.add(si); el.classList.toggle("selected"); });
  view.querySelectorAll(".lbl-btn").forEach((el) => el.onclick = () => { a.label = el.dataset.lbl; view.querySelectorAll(".lbl-btn").forEach((b) => b.classList.toggle("active", b === el)); });
  $("#ann-assist-btn").onclick = async () => { if (a.assist) { a.assist = null; drawAnnotation(view); return; } a.assist = await api(`/api/v1/annotations/assist/${encodeURIComponent(it.record_id)}`); drawAnnotation(view); };
  $("#ann-save").onclick = async () => {
    if (!a.label) { $("#ann-msg").innerHTML = `<span style="color:var(--err)">Select a label (1–7) first.</span>`; return; }
    try {
      const res = await api("/api/v1/annotations", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ record_id: it.record_id, reviewer_id: "vasud", assigned_label: a.label, selected_sentence_ids: [...a.sents].sort((x, y) => x - y), confidence: Number($("#ann-conf").value), rationale: $("#ann-rat").value, review_duration_seconds: (Date.now() - a.openedAt) / 1000 }) });
      it.review_status = res.saved.review_status; it.latest_annotation = res.saved; a.stats = res.stats;
      a.label = null; a.sents.clear(); a.assist = null;
      if (a.idx < a.items.length - 1) a.idx++;
      drawAnnotation(view);
    } catch (err) { $("#ann-msg").innerHTML = `<span style="color:var(--err)">${esc(err.message)}</span>`; }
  };
}

async function renderExperiments(view) {
  const e = state.exp;
  const qs = new URLSearchParams({ dataset: e.dataset, model: e.model, search: e.search });
  const data = await api(`/api/v1/experiments?${qs}`);
  e.items = data.items; e.datasets = data.datasets; e.models = data.models;
  view.innerHTML = `
    <h2 class="page-h">Experiments</h2><p class="page-sub">${data.total} verified experiment runs from SQLite (<span class="mono">experiment_runs_v5</span>).</p>
    <div class="filters">
      <select id="ex-ds"><option value="">All datasets</option>${e.datasets.map((d) => `<option value="${esc(d)}" ${e.dataset === d ? "selected" : ""}>${esc(d)}</option>`).join("")}</select>
      <select id="ex-md"><option value="">All algorithms</option>${e.models.map((m) => `<option value="${esc(m)}" ${e.model === m ? "selected" : ""}>${esc(m)}</option>`).join("")}</select>
      <input id="ex-q" placeholder="Search run ID / status…" value="${esc(e.search)}" />
    </div>
    <div class="table-wrap"><table><thead><tr><th>Dataset</th><th>Algorithm</th><th>Seed</th><th>Accuracy</th><th>Macro F1</th><th>ROC-AUC</th><th>Log Loss</th><th>Train (s)</th><th>Status</th><th>SHA</th></tr></thead><tbody>
    ${data.items.map((r) => `<tr><td>${esc(r.dataset_id)}</td><td class="mono">${esc(r.model_id)}</td><td class="mono">${esc(r.seed)}</td><td class="mono">${fmt(r.accuracy)}</td><td class="mono">${fmt(r.macro_f1)}</td><td class="mono">${fmt(r.roc_auc)}</td><td class="mono">${fmt(r.log_loss)}</td><td class="mono">${fmt(r.train_seconds)}</td><td><span class="badge ${r.status === "COMPLETED" ? "ok" : "warn"}">${esc(r.status)}</span></td><td class="mono muted">${esc(r.config_sha256)}</td></tr>`).join("")}
    </tbody></table></div>`;
  $("#ex-ds").onchange = (ev) => { e.dataset = ev.target.value; renderExperiments(view); };
  $("#ex-md").onchange = (ev) => { e.model = ev.target.value; renderExperiments(view); };
  $("#ex-q").oninput = (ev) => { e.search = ev.target.value; renderExperiments(view); };
}

async function renderModels(view) {
  const data = await api("/api/v1/models");
  view.innerHTML = `
    <h2 class="page-h">Model Registry</h2><p class="page-sub">${data.total} registered artifacts · ${data.promoted} promoted · Active runtime path: <span class="badge warn">deterministic_fallback</span></p>
    <div class="grid-2">
    ${data.items.map((m) => `<div class="card">
      <div class="between"><b class="mono">${esc(m.model_id)}</b><span class="badge ${m.status === "REJECTED" ? "err" : "accent"}">${esc(m.status)}</span></div>
      <div class="muted" style="font-size:12px;margin:6px 0">${esc(m.component)} · ${esc(m.model_family)} · v${esc(m.version)}</div>
      <div class="mono muted" style="font-size:11px;word-break:break-all">sha256: ${esc(m.artifact_sha256)}</div>
      <div style="margin-top:10px;font-size:12px">${Object.entries(m.metrics || {}).map(([k, v]) => `<span class="badge" style="margin:2px">${esc(k)}: ${fmt(v)}</span>`).join("")}</div>
      ${m.status === "REJECTED" ? `<div style="margin-top:8px;font-size:12px;color:var(--err)">Blocked: empty-evidence shortcut confirmed (303/303 INSUFFICIENT_EVIDENCE rows had 0-char evidence).</div>` : ""}
    </div>`).join("")}
    </div>`;
}

async function renderDatasets(view) {
  const data = await api("/api/v1/datasets");
  view.innerHTML = `
    <h2 class="page-h">Datasets</h2><p class="page-sub">Real provenance-separated datasets and SQLite v9 training pools.</p>
    <div class="table-wrap"><table><thead><tr><th>Dataset</th><th>Version</th><th>License</th><th>Total</th><th>Gold / Elig.</th><th>Weak / Other</th><th>Readiness</th></tr></thead><tbody>
    ${data.items.map((d) => `<tr><td><b>${esc(d.name)}</b></td><td class="mono">${esc(d.version)}</td><td>${esc(d.license)}</td><td class="mono">${d.total_records}</td><td class="mono">${d.gold_records}</td><td class="mono">${d.weak_records}</td><td><span class="badge accent">${esc(d.readiness)}</span></td></tr>`).join("")}
    </tbody></table></div>`;
}

async function renderMemory(view) {
  const data = await api("/api/v1/memory");
  view.innerHTML = `
    <h2 class="page-h">Research Memory</h2><p class="page-sub">${data.total} persistent research memories stored in SQLite.</p>
    <div class="table-wrap"><table><thead><tr><th>Type</th><th>Title / Summary</th><th>Dataset</th><th>Algorithm</th><th>Status</th></tr></thead><tbody>
    ${data.items.map((m) => `<tr><td><span class="badge">${esc(m.memory_type)}</span></td><td>${esc(m.title)}</td><td class="mono">${esc(m.dataset_id || "—")}</td><td class="mono">${esc(m.model_id || "—")}</td><td><span class="badge ok">${esc(m.status)}</span></td></tr>`).join("")}
    </tbody></table></div>`;
}

async function renderGraph(view) {
  const g = await api("/api/v1/knowledge-graph");
  const W = 760, H = 460, cx = W / 2, cy = H / 2, r = Math.min(W, H) * 0.39;
  const pos = {};
  g.nodes.forEach((n, i) => { const a = (2 * Math.PI * i) / Math.max(g.nodes.length, 1); pos[n.id] = { x: cx + r * Math.cos(a), y: cy + r * Math.sin(a) }; });
  const color = { model: "#818cf8", claim: "#f59e0b", memory: "#38bdf8", dataset: "#4ade80", algorithm: "#f472b6" };
  view.innerHTML = `
    <h2 class="page-h">Knowledge Graph</h2><p class="page-sub">${g.total_nodes} real entities · ${g.total_edges} relationships from SQLite.</p>
    <div class="graph-wrap">
      <div class="card" style="padding:8px;overflow:auto"><svg viewBox="0 0 ${W} ${H}" style="width:100%;max-height:66vh">
        ${g.edges.map((e) => { const a = pos[e.source], b = pos[e.target]; return a && b ? `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="var(--border)" stroke-width="1"/>` : ""; }).join("")}
        ${g.nodes.map((n) => { const p = pos[n.id]; return `<g class="gnode" data-id="${esc(n.id)}" style="cursor:pointer"><circle cx="${p.x}" cy="${p.y}" r="9" fill="${color[n.kind] || "#94a3b8"}"/><text x="${p.x + 12}" y="${p.y + 4}" font-size="10" fill="var(--text)">${esc(n.label.slice(0, 18))}</text></g>`; }).join("")}
      </svg></div>
      <div class="card" id="g-info"><b style="font-size:13px">Node Inspector</b><p class="muted" style="font-size:12px">Click any node to inspect real entity metadata.</p><div class="row">${Object.entries(color).map(([k, v]) => `<span class="badge"><span style="width:8px;height:8px;border-radius:99px;background:${v};margin-right:4px"></span>${k}</span>`).join("")}</div></div>
    </div>`;
  view.querySelectorAll(".gnode").forEach((el) => el.onclick = () => {
    const n = g.nodes.find((x) => x.id === el.dataset.id);
    $("#g-info").innerHTML = `<b style="font-size:13px">${esc(n.label)}</b><div class="muted mono" style="font-size:11px;margin:6px 0">${esc(n.id)}</div><span class="badge accent">${esc(n.kind)}</span>`;
  });
}

async function renderSettings(view) {
  const [sb, caps] = await Promise.all([api("/api/v1/sandbox"), api("/api/v1/capabilities")]);
  view.innerHTML = `
    <h2 class="page-h">Sandbox &amp; Settings</h2><p class="page-sub">Localhost-only execution governance and capability status.</p>
    <div class="grid-2">
      <div class="card"><b>Docker Sandbox Status</b><div style="margin-top:10px"><span class="badge ${sb.ready ? "ok" : "warn"}">${sb.ready ? "READY" : "UNAVAILABLE"}</span></div><div class="mono muted" style="font-size:11.5px;margin-top:8px;word-break:break-all">Image: ${esc(sb.image_id || "—")}</div><div class="muted" style="font-size:12px;margin-top:6px">User: 65534:65534 · Network: disabled · 1 CPU · 512 MiB RAM · PIDs: 64</div></div>
      <div class="card"><b>Capabilities</b><table><tbody>${Object.entries(caps).map(([k, v]) => `<tr><td class="mono">${esc(k)}</td><td><span class="badge">${esc(v)}</span></td></tr>`).join("")}</tbody></table></div>
    </div>`;
}

// Navigation & Keyboard Shortcuts
document.querySelectorAll(".nav-item").forEach((b) => b.onclick = () => go(b.dataset.route));
$("#collapse-btn").onclick = () => $("#app").classList.toggle("collapsed");
$("#theme-btn").onclick = () => applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");

const paletteOv = $("#palette-ov"), paletteIn = $("#palette-in"), paletteList = $("#palette-list");
function openPalette() { paletteOv.classList.add("open"); paletteIn.value = ""; drawPalette(""); paletteIn.focus(); }
function drawPalette(q) {
  const hits = Object.entries(ROUTE_TITLES).filter(([, t]) => t.toLowerCase().includes(q.toLowerCase()));
  paletteList.innerHTML = hits.map(([k, t]) => `<div class="palette-item" data-r="${k}"><span>${t}</span><span class="muted mono">/${k}</span></div>`).join("");
  paletteList.querySelectorAll(".palette-item").forEach((el) => el.onclick = () => { paletteOv.classList.remove("open"); go(el.dataset.r); });
}
$("#cmd-btn").onclick = openPalette;
paletteOv.onclick = (e) => { if (e.target === paletteOv) paletteOv.classList.remove("open"); };
paletteIn.oninput = (e) => drawPalette(e.target.value);

document.addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); return; }
  if (e.key === "Escape") { paletteOv.classList.remove("open"); $("#app").classList.remove("focus-mode"); return; }
  if (state.route === "annotation") {
    if (e.target.tagName === "TEXTAREA" || e.target.tagName === "INPUT") { if (e.ctrlKey && e.key === "Enter") $("#ann-save")?.click(); return; }
    if (e.key >= "1" && e.key <= "7") { const btn = document.querySelectorAll(".lbl-btn")[Number(e.key) - 1]; if (btn) btn.click(); }
    if (e.key === "[") $("#ann-prev")?.click();
    if (e.key === "]") $("#ann-next")?.click();
  }
});

renderRoute();
