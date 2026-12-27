/**
 * DomoLink Matter — Unified Matter & Thread Health Supervisor Panel
 * Custom Web Component <domolink-matter-panel>
 */

function esc(v) {
  return String(v ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatUptime(sec) {
  if (sec === null || sec === undefined) return "—";
  const s = Number(sec);
  if (Number.isNaN(s) || s < 0) return "—";
  const d = Math.floor(s / 86400);
  const h = Math.floor((s % 86400) / 3600);
  const m = Math.floor((s % 3600) / 60);
  if (d > 0) return `${d}j ${h}h`;
  if (h > 0) return `${h}h ${m}m`;
  return `${m} min`;
}

function rssiColor(rssi) {
  if (rssi === null || rssi === undefined) return "#94a3b8";
  if (rssi >= -72) return "#34d399";
  if (rssi >= -82) return "#38bdf8";
  if (rssi >= -86) return "#fbbf24";
  return "#f87171";
}

function renderThreadTopologySvg(nodes) {
  const threadNodes = (nodes || []).filter((n) => n.transport === "thread");
  if (!threadNodes.length) {
    return `<div class="empty-box">Aucun appareil Thread détecté sur ce serveur Matter.</div>`;
  }

  // Group children by parent_ext_addr
  const parentGroups = new Map();
  for (const n of threadNodes) {
    const pKey = (n.thread && n.thread.parent_ext_addr) || "border_router";
    if (!parentGroups.has(pKey)) parentGroups.set(pKey, []);
    parentGroups.get(pKey).push(n);
  }

  const parents = Array.from(parentGroups.keys());
  const width = 920;
  const maxChildren = Math.max(...Array.from(parentGroups.values()).map((a) => a.length), 1);
  const height = Math.max(360, 140 + maxChildren * 74);

  const hubX = 120;
  const hubY = height / 2;
  const parentX = 390;
  const childX = 720;

  let lines = "";
  let circles = "";

  // Hub node (Home Assistant Matter Border Router)
  circles += `
    <g transform="translate(${hubX},${hubY})">
      <circle r="44" fill="rgba(56,189,248,0.16)" stroke="#38bdf8" stroke-width="2.5"/>
      <text text-anchor="middle" y="-4" fill="#e2e8f0" font-size="12" font-weight="700">Matter</text>
      <text text-anchor="middle" y="13" fill="#94a3b8" font-size="10">Border Router</text>
    </g>`;

  parents.forEach((pKey, pIdx) => {
    const py = ((pIdx + 1) / (parents.length + 1)) * (height - 80) + 40;
    const pLabel = pKey === "border_router" ? "Routeur Principal" : `Parent …${String(pKey).slice(-5)}`;
    const children = parentGroups.get(pKey) || [];

    lines += `<line x1="${hubX + 44}" y1="${hubY}" x2="${parentX - 34}" y2="${py}" stroke="#38bdf8" stroke-width="2" stroke-opacity="0.55"/>`;
    circles += `
      <g transform="translate(${parentX},${py})">
        <circle r="34" fill="rgba(99,102,241,0.18)" stroke="#818cf8" stroke-width="2"/>
        <text text-anchor="middle" y="-2" fill="#e2e8f0" font-size="11" font-weight="600">Routeur</text>
        <text text-anchor="middle" y="12" fill="#94a3b8" font-size="9">${esc(pLabel)}</text>
      </g>`;

    const span = Math.min(height - 60, Math.max(120, children.length * 68));
    children.forEach((child, cIdx) => {
      const cy =
        children.length === 1
          ? py
          : py - span / 2 + (cIdx / (children.length - 1)) * span;
      const clampedY = Math.max(36, Math.min(height - 36, cy));
      const rssi = child.thread ? child.thread.rssi_avg_dbm : null;
      const lqi = child.thread ? (child.thread.lqi_out ?? child.thread.lqi_in) : null;
      const col = child.is_ghost_duplicate ? "#ef4444" : (!child.available ? "#64748b" : rssiColor(rssi));
      const dash = child.available ? "" : 'stroke-dasharray="5,4"';
      const midX = (parentX + 34 + childX - 110) / 2;
      const midY = (py + clampedY) / 2 - 5;

      lines += `<line x1="${parentX + 34}" y1="${py}" x2="${childX - 110}" y2="${clampedY}" stroke="${col}" stroke-width="2" ${dash}/>`;
      lines += `<text x="${midX}" y="${midY}" text-anchor="middle" fill="${col}" font-size="10" font-weight="600">${
        rssi !== null && rssi !== undefined ? `${rssi} dBm` : "—"
      }${lqi !== null && lqi !== undefined ? ` • LQI ${lqi}` : ""}</text>`;

      const shortName = (child.name || `Node #${child.node_id}`).slice(0, 22);
      circles += `
        <g transform="translate(${childX - 110},${clampedY - 22})">
          <rect width="230" height="44" rx="10" fill="rgba(15,23,42,0.9)" stroke="${col}" stroke-width="1.6"/>
          <text x="12" y="18" fill="#f1f5f9" font-size="11.5" font-weight="600">#${child.node_id} ${esc(shortName)}</text>
          <text x="12" y="34" fill="#94a3b8" font-size="10">${
            child.is_ghost_duplicate
              ? "👻 Nœud fantôme"
              : (child.available ? "● En ligne" : "○ Hors ligne")
          }${child.battery_pct !== null && child.battery_pct !== undefined ? ` • 🔋 ${child.battery_pct}%` : ""}</text>
        </g>`;
    });
  });

  return `
    <div style="overflow-x:auto;">
      <svg viewBox="0 0 ${width} ${height}" style="width:100%;max-width:960px;height:auto;display:block;margin:0 auto;">
        ${lines}
        ${circles}
      </svg>
    </div>`;
}

class DomoLinkMatterPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._data = null;
    this._tab = "overview";
    this._filter = "all";
    this._search = "";
    this._busy = false;
    this._toast = "";
    this._pollTimer = null;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) this._fetch(true);
  }

  connectedCallback() {
    this._render();
    if (this._hass) this._fetch(true);
    this._pollTimer = setInterval(() => this._fetch(false), 20000);
  }

  disconnectedCallback() {
    if (this._pollTimer) {
      clearInterval(this._pollTimer);
      this._pollTimer = null;
    }
  }

  _notify(msg) {
    this._toast = msg;
    this._render();
    setTimeout(() => {
      if (this._toast === msg) {
        this._toast = "";
        this._render();
      }
    }, 4000);
  }

  async _fetch(force = false) {
    if (!this._hass || (!force && this._busy)) return;
    try {
      this._data = await this._hass.callWS({ type: "domolink_matter/get_dashboard" });
      this._render();
    } catch (err) {
      if (force) this._notify(`Erreur chargement : ${(err && err.message) || "serveur Matter indisponible"}`);
    }
  }

  async _callAction(payload, okMsg) {
    if (!this._hass || this._busy) return;
    this._busy = true;
    this._render();
    try {
      await this._hass.callWS(payload);
      if (okMsg) this._notify(okMsg);
      await this._fetch(true);
    } catch (err) {
      this._notify(`Erreur : ${(err && err.message) || "commande refusée"}`);
    } finally {
      this._busy = false;
      this._render();
    }
  }

  async _copyDiagnostic(nodeId) {
    if (!this._hass) return;
    try {
      const res = await this._hass.callWS({
        type: "domolink_matter/get_diagnostic",
        node_id: Number(nodeId),
      });
      const txt = JSON.stringify(res.diagnostic || res, null, 2);
      if (navigator.clipboard && navigator.clipboard.writeText) {
        await navigator.clipboard.writeText(txt);
        this._notify(`Diagnostic anonymisé du nœud #${nodeId} copié`);
      } else {
        this._notify("Presse-papiers indisponible");
      }
    } catch (err) {
      this._notify(`Erreur diagnostic : ${(err && err.message) || "échec"}`);
    }
  }

  _render() {
    const d = this._data;
    const kpis = (d && d.kpis) || { total: 0, online: 0, offline: 0, thread: 0, wifi: 0, ghosts: 0, issues: 0 };
    const nodes = (d && d.nodes) || [];
    const issues = (d && d.audit_issues) || [];
    const score = d ? d.audit_score : 100;
    const scoreColor = score >= 85 ? "#34d399" : score >= 60 ? "#fbbf24" : "#f87171";

    const q = this._search.trim().toLowerCase();
    const filteredNodes = nodes.filter((n) => {
      if (this._filter === "online" && !n.available) return false;
      if (this._filter === "offline" && n.available) return false;
      if (this._filter === "thread" && n.transport !== "thread") return false;
      if (this._filter === "wifi" && n.transport !== "wifi") return false;
      if (this._filter === "battery" && !n.is_battery_powered) return false;
      if (this._filter === "ghost" && !n.is_ghost_duplicate) return false;
      if (q) {
        const hay = `${n.node_id} ${n.name} ${n.area || ""} ${n.manufacturer} ${n.model} ${n.product_code || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const styles = `<style>
      :host { display:block; min-height:100vh; background:#0b1120; color:#e2e8f0; font-family:Inter,system-ui,-apple-system,sans-serif; }
      .wrap { max-width:1320px; margin:0 auto; padding:20px; }
      .header { display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; margin-bottom:18px; }
      .title-row { display:flex; align-items:center; gap:12px; }
      .logo { width:42px; height:42px; border-radius:12px; background:linear-gradient(135deg,#0ea5e9,#6366f1); display:flex; align-items:center; justify-content:center; font-size:20px; box-shadow:0 6px 20px rgba(14,165,233,0.35); }
      h1 { margin:0; font-size:20px; font-weight:700; }
      .sub { color:#94a3b8; font-size:12px; }
      .tabs { display:flex; gap:8px; flex-wrap:wrap; margin-bottom:18px; }
      .tab { background:#111827; color:#cbd5e1; border:1px solid rgba(255,255,255,0.1); border-radius:10px; padding:8px 14px; cursor:pointer; font-size:13px; font-weight:600; }
      .tab.active { background:#0ea5e9; color:#0b1120; border-color:#0ea5e9; }
      .grid-kpi { display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:12px; margin-bottom:18px; }
      .card { background:#111827; border:1px solid rgba(255,255,255,0.08); border-radius:14px; padding:16px; }
      .kpi-lbl { font-size:11px; text-transform:uppercase; letter-spacing:.05em; color:#94a3b8; }
      .kpi-val { font-size:26px; font-weight:800; margin-top:4px; }
      .nodes-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(340px,1fr)); gap:14px; }
      .node-card { background:#111827; border:1px solid rgba(255,255,255,0.09); border-radius:14px; padding:14px 16px; display:flex; flex-direction:column; gap:10px; }
      .node-card.offline { opacity:0.78; border-color:rgba(148,163,184,0.28); }
      .node-card.ghost { border-color:rgba(248,113,113,0.65); background:rgba(127,29,29,0.18); }
      .pill { display:inline-flex; align-items:center; gap:5px; padding:3px 9px; border-radius:999px; font-size:11px; font-weight:600; background:rgba(255,255,255,0.06); }
      .pill.ok { color:#34d399; background:rgba(52,211,153,0.12); }
      .pill.ko { color:#f87171; background:rgba(248,113,113,0.14); }
      .pill.warn { color:#fbbf24; background:rgba(251,191,36,0.14); }
      .pill.info { color:#38bdf8; background:rgba(56,189,248,0.14); }
      .meta-row { display:flex; flex-wrap:wrap; gap:6px; align-items:center; }
      .actions { display:flex; flex-wrap:wrap; gap:6px; }
      button { background:#1e293b; color:#e2e8f0; border:1px solid rgba(255,255,255,0.12); border-radius:8px; padding:6px 10px; font-size:12px; cursor:pointer; font-weight:500; }
      button:hover:not(:disabled) { border-color:#38bdf8; }
      button.primary { background:#0ea5e9; color:#0b1120; border-color:#0ea5e9; font-weight:700; }
      button.danger { background:rgba(239,68,68,0.15); color:#f87171; border-color:rgba(239,68,68,0.4); }
      button:disabled { opacity:0.5; cursor:not-allowed; }
      input[type="search"] { background:#0f172a; color:#f1f5f9; border:1px solid rgba(255,255,255,0.14); border-radius:10px; padding:8px 12px; font-size:13px; min-width:240px; }
      .issue { padding:12px 14px; border-radius:12px; background:rgba(255,255,255,0.03); border-left:4px solid #38bdf8; margin-bottom:10px; display:flex; justify-content:space-between; align-items:center; gap:12px; flex-wrap:wrap; }
      .issue.critical { border-left-color:#f87171; }
      .issue.warning { border-left-color:#fbbf24; }
      .toast { position:fixed; bottom:20px; right:20px; background:#0ea5e9; color:#0b1120; padding:10px 16px; border-radius:10px; font-weight:700; font-size:13px; box-shadow:0 8px 24px rgba(0,0,0,0.4); z-index:99; }
      .empty-box { padding:24px; text-align:center; color:#94a3b8; }
    </style>`;

    let bodyHtml = "";
    if (!d) {
      bodyHtml = `<div class="card"><div class="empty-box">Connexion au serveur Matter en cours…</div></div>`;
    } else if (this._tab === "overview") {
      bodyHtml = `
        <div class="grid-kpi">
          <div class="card"><div class="kpi-lbl">Score Santé</div><div class="kpi-val" style="color:${scoreColor};">${score}<span style="font-size:14px;color:#94a3b8;">/100</span></div></div>
          <div class="card"><div class="kpi-lbl">En ligne</div><div class="kpi-val" style="color:#34d399;">${kpis.online}<span style="font-size:14px;color:#94a3b8;"> / ${kpis.total}</span></div></div>
          <div class="card"><div class="kpi-lbl">Hors ligne</div><div class="kpi-val" style="color:${kpis.offline > 0 ? "#fbbf24" : "#94a3b8"};">${kpis.offline}</div></div>
          <div class="card"><div class="kpi-lbl">Thread</div><div class="kpi-val" style="color:#38bdf8;">${kpis.thread}</div></div>
          <div class="card"><div class="kpi-lbl">Wi-Fi</div><div class="kpi-val" style="color:#a78bfa;">${kpis.wifi}</div></div>
          <div class="card"><div class="kpi-lbl">Nœuds Fantômes</div><div class="kpi-val" style="color:${kpis.ghosts > 0 ? "#f87171" : "#34d399"};">${kpis.ghosts}</div></div>
        </div>
        <div class="card">
          <strong style="display:block;margin-bottom:12px;font-size:15px;">🩺 Audit Santé Matter &amp; Thread (${issues.length})</strong>
          ${
            issues.length === 0
              ? `<div class="empty-box" style="color:#34d399;">✓ Aucune anomalie détectée sur votre réseau Matter / Thread.</div>`
              : issues
                  .map(
                    (it) => `<div class="issue ${esc(it.severity)}">
                      <div style="flex:1 1 320px;">
                        <strong>${it.severity === "critical" ? "🔴" : "🟡"} ${esc(it.title)}</strong>
                        <div class="sub" style="margin-top:4px;color:#cbd5e1;">${esc(it.detail)}</div>
                        <div class="sub" style="margin-top:3px;">💡 ${esc(it.recommendation)}</div>
                      </div>
                      <div class="actions">
                        ${it.node_id && it.code === "ghost_duplicate" ? `<button class="danger btn-remove" data-nid="${it.node_id}" ${this._busy ? "disabled" : ""}>🗑 Supprimer #${it.node_id}</button>` : ""}
                        ${it.node_id && it.code !== "ghost_duplicate" ? `<button class="btn-interview" data-nid="${it.node_id}" ${this._busy ? "disabled" : ""}>🔄 Ré-interviewer</button>` : ""}
                      </div>
                    </div>`
                  )
                  .join("")
          }
        </div>`;
    } else if (this._tab === "nodes") {
      bodyHtml = `
        <div class="card" style="margin-bottom:14px;display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;">
          <input type="search" id="inp-search" placeholder="Rechercher nom, pièce, fabricant, #node…" value="${esc(this._search)}" />
          <div class="actions">
            ${[
              ["all", `Tous (${nodes.length})`],
              ["online", `En ligne (${kpis.online})`],
              ["offline", `Hors ligne (${kpis.offline})`],
              ["thread", `Thread (${kpis.thread})`],
              ["wifi", `Wi-Fi (${kpis.wifi})`],
              ["battery", "Sur pile"],
              ["ghost", `Fantômes (${kpis.ghosts})`],
            ]
              .map(([k, lbl]) => `<button class="flt-btn ${this._filter === k ? "primary" : ""}" data-flt="${k}">${lbl}</button>`)
              .join("")}
          </div>
        </div>
        <div class="nodes-grid">
          ${
            filteredNodes.length === 0
              ? `<div class="card"><div class="empty-box">Aucun appareil ne correspond à ce filtre.</div></div>`
              : filteredNodes
                  .map((n) => {
                    const th = n.thread;
                    const rssi = th ? th.rssi_avg_dbm : n.wifi_rssi_dbm;
                    return `<div class="node-card ${n.is_ghost_duplicate ? "ghost" : (n.available ? "" : "offline")}">
                      <div style="display:flex;justify-content:space-between;align-items:flex-start;gap:8px;">
                        <div>
                          <strong style="font-size:15px;">#${n.node_id} ${esc(n.name)}</strong>
                          <div class="sub">${esc(n.area || "Sans pièce")} • ${esc(n.manufacturer)} ${esc(n.model)}${n.software_version ? ` (FW ${esc(n.software_version)})` : ""}</div>
                        </div>
                        <span class="pill ${n.is_ghost_duplicate ? "ko" : (n.available ? "ok" : "ko")}">
                          ${n.is_ghost_duplicate ? "👻 Fantôme" : (n.available ? "● En ligne" : "○ Hors ligne")}
                        </span>
                      </div>
                      <div class="meta-row">
                        <span class="pill info">${esc(String(n.transport || "").toUpperCase())}${th && th.channel ? ` CH ${th.channel}` : ""}</span>
                        ${n.primary_state_label ? `<span class="pill">${esc(n.primary_state_label)}</span>` : ""}
                        ${n.battery_pct !== null && n.battery_pct !== undefined ? `<span class="pill ${n.battery_pct <= 20 ? "warn" : "ok"}">🔋 ${n.battery_pct}%${n.battery_voltage_v ? ` (${n.battery_voltage_v}V)` : ""}${n.battery_type ? ` • ${esc(n.battery_type)}` : ""}</span>` : ""}
                        ${rssi !== null && rssi !== undefined ? `<span class="pill" style="color:${rssiColor(rssi)};">📶 ${rssi} dBm${th && th.lqi_out != null ? ` • LQI ${th.lqi_out}/3` : ""}</span>` : ""}
                        ${n.is_icd ? `<span class="pill">💤 ICD ${Math.round((n.icd_idle_seconds || 1800) / 60)}m</span>` : ""}
                        <span class="pill ${n.is_battery_powered && n.commissioned_fabrics >= 3 ? "warn" : ""}">🔑 ${n.commissioned_fabrics} fabric${n.commissioned_fabrics > 1 ? "s" : ""}</span>
                      </div>
                      <div class="sub">
                        Uptime : ${esc(formatUptime(n.uptime_seconds))} • Reboots : ${n.reboot_count ?? "—"}${n.boot_reason ? ` (${esc(n.boot_reason)})` : ""}
                        ${n.fabrics && n.fabrics.length ? `<br/>Contrôleurs : ${n.fabrics.map((f) => `${esc(f.vendor_name)}${f.label ? ` (${esc(f.label)})` : ""}`).join(", ")}` : ""}
                      </div>
                      <div class="actions">
                        ${n.supports_identify && n.available ? `<button class="btn-identify" data-nid="${n.node_id}" data-ep="${n.identify_endpoint || 1}" ${this._busy ? "disabled" : ""}>💡 Identifier</button>` : ""}
                        <button class="btn-interview" data-nid="${n.node_id}" ${this._busy ? "disabled" : ""}>🔄 Ré-interviewer</button>
                        <button class="btn-ping" data-nid="${n.node_id}" ${this._busy ? "disabled" : ""}>🏓 Ping</button>
                        <button class="btn-diag" data-nid="${n.node_id}">📋 Diagnostic</button>
                        <button class="danger btn-remove" data-nid="${n.node_id}" ${this._busy ? "disabled" : ""}>🗑</button>
                      </div>
                    </div>`;
                  })
                  .join("")
          }
        </div>`;
    } else if (this._tab === "topology") {
      bodyHtml = `
        <div class="card">
          <strong style="display:block;margin-bottom:8px;font-size:15px;">🕸️ Topologie Maillage Thread (RSSI &amp; LQI en direct)</strong>
          <div class="sub" style="margin-bottom:14px;">Vert ≥ -72 dBm • Bleu -73 à -82 dBm • Jaune -83 à -86 dBm • Rouge ≤ -87 dBm ou Fantôme</div>
          ${renderThreadTopologySvg(nodes)}
        </div>`;
    }

    this.shadowRoot.innerHTML = `${styles}
      <div class="wrap">
        <div class="header">
          <div class="title-row">
            <div class="logo">💠</div>
            <div>
              <h1>DomoLink Matter <span class="pill info">v${esc((d && d.version) || "1.0.0")}</span></h1>
              <div class="sub">Supervision Matter &amp; Thread 100 % locale • ${esc((d && d.ws_url) || "")}</div>
            </div>
          </div>
          <div class="actions">
            <button class="primary" id="btn-refresh" ${this._busy ? "disabled" : ""}>↻ Actualiser</button>
          </div>
        </div>
        <div class="tabs">
          <button class="tab ${this._tab === "overview" ? "active" : ""}" data-tab="overview">🩺 Vue d'ensemble &amp; Audit</button>
          <button class="tab ${this._tab === "nodes" ? "active" : ""}" data-tab="nodes">🧩 Appareils Matter (${nodes.length})</button>
          <button class="tab ${this._tab === "topology" ? "active" : ""}" data-tab="topology">🕸️ Topologie Thread</button>
        </div>
        ${bodyHtml}
      </div>
      ${this._toast ? `<div class="toast">${esc(this._toast)}</div>` : ""}`;

    const sr = this.shadowRoot;
    sr.querySelectorAll(".tab").forEach((b) => {
      b.onclick = () => {
        this._tab = b.dataset.tab;
        this._render();
      };
    });
    const btnRef = sr.getElementById("btn-refresh");
    if (btnRef) btnRef.onclick = () => this._callAction({ type: "domolink_matter/refresh" }, "Réseau Matter actualisé");

    const inpS = sr.getElementById("inp-search");
    if (inpS) {
      inpS.oninput = () => {
        this._search = inpS.value;
        this._render();
      };
    }
    sr.querySelectorAll(".flt-btn").forEach((b) => {
      b.onclick = () => {
        this._filter = b.dataset.flt;
        this._render();
      };
    });
    sr.querySelectorAll(".btn-identify").forEach((b) => {
      b.onclick = () =>
        this._callAction(
          { type: "domolink_matter/identify_node", node_id: Number(b.dataset.nid), endpoint_id: Number(b.dataset.ep || 1) },
          `LED d'identification déclenchée sur #${b.dataset.nid}`
        );
    });
    sr.querySelectorAll(".btn-interview").forEach((b) => {
      b.onclick = () =>
        this._callAction(
          { type: "domolink_matter/interview_node", node_id: Number(b.dataset.nid) },
          `Ré-interview lancée sur #${b.dataset.nid}`
        );
    });
    sr.querySelectorAll(".btn-ping").forEach((b) => {
      b.onclick = () =>
        this._callAction(
          { type: "domolink_matter/ping_node", node_id: Number(b.dataset.nid) },
          `Ping envoyé au nœud #${b.dataset.nid}`
        );
    });
    sr.querySelectorAll(".btn-diag").forEach((b) => {
      b.onclick = () => this._copyDiagnostic(b.dataset.nid);
    });
    sr.querySelectorAll(".btn-remove").forEach((b) => {
      b.onclick = () => {
        const nid = Number(b.dataset.nid);
        if (confirm(`Supprimer définitivement le nœud Matter #${nid} du Matter Server ?`)) {
          this._callAction(
            { type: "domolink_matter/remove_node", node_id: nid },
            `Nœud #${nid} supprimé du Matter Server`
          );
        }
      };
    });
  }
}

if (!customElements.get("domolink-matter-panel")) {
  customElements.define("domolink-matter-panel", DomoLinkMatterPanel);
}
