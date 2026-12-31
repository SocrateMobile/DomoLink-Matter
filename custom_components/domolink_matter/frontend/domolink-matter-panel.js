/* DomoLink Matter v2.0.0 — Interactive Matter & Thread Supervision Panel */

const LABEL_COLORS = {
  red: "#ef4444",
  pink: "#ec4899",
  purple: "#a855f7",
  deep_purple: "#8b5cf6",
  indigo: "#6366f1",
  blue: "#3b82f6",
  light_blue: "#0ea5e9",
  cyan: "#06b6d4",
  teal: "#14b8a6",
  green: "#22c55e",
  light_green: "#84cc16",
  lime: "#a3e635",
  yellow: "#eab308",
  amber: "#f59e0b",
  orange: "#f97316",
  deep_orange: "#ea580c",
  brown: "#a16207",
  grey: "#64748b",
  blue_grey: "#475569",
};

class DomoLinkMatterPanel extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._hass = null;
    this._data = null;
    this._tab = "overview";
    this._filter = "all";
    this._areaFilter = "";
    this._labelFilter = "";
    this._sortBy = "default";
    this._search = "";
    this._topoTransport = "all";
    this._topoArea = "";
    this._topoZoom = 1.0;
    this._topoShowImages = true;
    this._topoShowEntities = true;
    this._topoShowMeta = true;
    this._topoShowSwitch = true;

    this._modalNodeId = null;
    this._modalTab = "entities";
    this._modalDetails = null;
    this._modalLoading = false;
    this._commissioning = null;
    this._pingResult = null;
    this._otaResult = null;

    this._loading = false;
    this._toast = null;
    this._toastTimer = null;
    this._pollTimer = null;
  }

  set hass(hass) {
    const first = !this._hass;
    this._hass = hass;
    if (first) {
      this._fetchDashboard();
      this._pollTimer = setInterval(() => this._fetchDashboard(true), 25000);
    } else if (this._data && this._data.nodes && hass && hass.states) {
      if (this._syncFromHassStates(hass.states)) {
        this._render();
      }
    }
  }

  _fmtLiveState(domain, raw, unit, devClass) {
    const low = String(raw || "").toLowerCase();
    if (low === "unavailable" || low === "unknown") return "Indisponible";
    if (domain === "switch" || domain === "light" || domain === "fan") return low === "on" ? "Allumé" : "Éteint";
    if (domain === "lock") return ({ locked: "Verrouillé", unlocked: "Déverrouillé", jammed: "Bloqué" }[low] || raw);
    if (domain === "cover") return ({ open: "Ouvert", closed: "Fermé", opening: "Ouverture", closing: "Fermeture" }[low] || raw);
    if (domain === "update") return low === "on" ? "MAJ disponible" : "À jour";
    if (domain === "binary_sensor") {
      if (["door", "window", "opening", "garage_door"].includes(devClass)) return low === "on" ? "Ouvert" : "Fermé";
      if (["motion", "occupancy", "presence"].includes(devClass)) return low === "on" ? "Présence" : "RAS";
      return low === "on" ? "Actif" : "Inactif";
    }
    return unit ? `${raw} ${unit}` : raw;
  }

  _syncFromHassStates(states) {
    let changed = false;
    for (const node of this._data.nodes || []) {
      for (const ent of node.entities || []) {
        const st = states[ent.entity_id];
        if (!st) continue;
        const raw = String(st.state);
        if (ent.state !== raw) {
          ent.state = raw;
          ent.friendly_value = this._fmtLiveState(
            ent.domain,
            raw,
            (st.attributes && st.attributes.unit_of_measurement) || ent.unit,
            (st.attributes && st.attributes.device_class) || ent.device_class
          );
          if (ent.domain === "switch" || ent.domain === "light" || ent.domain === "fan") ent.is_on = raw === "on";
          else if (ent.domain === "lock") ent.is_on = raw === "locked";
          else if (ent.domain === "cover") ent.is_on = raw === "open";
          if (node.primary_control_entity_id === ent.entity_id && ent.is_on != null) {
            node.is_on = ent.is_on;
            node.primary_state_label = ent.friendly_value;
          }
          if (ent.domain === "update") {
            node.ota_update_available = raw === "on";
            if (st.attributes) {
              node.ota_in_progress = Boolean(st.attributes.in_progress);
              if (st.attributes.latest_version) node.ota_target_version = String(st.attributes.latest_version);
            }
          }
          changed = true;
        }
      }
    }
    return changed;
  }

  disconnectedCallback() {
    if (this._pollTimer) {
      clearInterval(this._pollTimer);
      this._pollTimer = null;
    }
  }

  async _ws(type, payload = {}) {
    if (!this._hass) throw new Error("Home Assistant non connecté");
    return this._hass.callWS({ type, ...payload });
  }

  async _fetchDashboard(silent = false) {
    if (!this._hass) return;
    if (!silent) {
      this._loading = true;
      this._render();
    }
    try {
      this._data = await this._ws("domolink_matter/get_dashboard");
      if (this._modalNodeId != null) {
        this._refreshModalDetails(true);
      }
    } catch (err) {
      if (!silent) this._showToast(`Erreur de chargement : ${err.message || err}`, true);
    } finally {
      this._loading = false;
      this._render();
    }
  }

  async _refreshModalDetails(silent = false) {
    if (this._modalNodeId == null) return;
    if (!silent) {
      this._modalLoading = true;
      this._render();
    }
    try {
      this._modalDetails = await this._ws("domolink_matter/get_node_details", {
        node_id: this._modalNodeId,
      });
    } catch (err) {
      if (!silent) this._showToast(`Erreur détails : ${err.message || err}`, true);
    } finally {
      this._modalLoading = false;
      this._render();
    }
  }

  _openModal(nodeId, initialTab = "entities") {
    this._modalNodeId = Number(nodeId);
    this._modalTab = initialTab;
    this._modalDetails = null;
    this._commissioning = null;
    this._pingResult = null;
    this._otaResult = null;
    this._render();
    this._refreshModalDetails();
  }

  _closeModal() {
    this._modalNodeId = null;
    this._modalDetails = null;
    this._commissioning = null;
    this._pingResult = null;
    this._otaResult = null;
    this._render();
  }

  _showToast(msg, isError = false) {
    this._toast = { msg, isError };
    this._render();
    clearTimeout(this._toastTimer);
    this._toastTimer = setTimeout(() => {
      this._toast = null;
      this._render();
    }, 4500);
  }

  _esc(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  _fmtUptime(sec) {
    if (sec == null) return "—";
    const d = Math.floor(sec / 86400);
    const h = Math.floor((sec % 86400) / 3600);
    const m = Math.floor((sec % 3600) / 60);
    if (d > 0) return `${d}j ${h}h`;
    if (h > 0) return `${h}h ${m}m`;
    return `${m}m`;
  }

  _signalColor(rssi) {
    if (rssi == null) return "#64748b";
    if (rssi >= -72) return "#22c55e";
    if (rssi >= -82) return "#38bdf8";
    if (rssi >= -86) return "#f59e0b";
    return "#ef4444";
  }

  _rssiStrength(rssi) {
    if (rssi == null || Number.isNaN(Number(rssi))) return 0.55;
    const v = Number(rssi);
    return Math.max(0.08, Math.min(1, (v + 95) / 50));
  }

  _onlineHaloInlineStyle(n) {
    if (!n.available || n.is_ghost_duplicate) return "";
    const rssi = n.thread ? n.thread.rssi_avg_dbm : n.wifi_rssi_dbm;
    const q = this._rssiStrength(rssi);
    const b1 = (4 + q * 18).toFixed(1);
    const s1 = (q * 4).toFixed(1);
    const b2 = (8 + q * 34).toFixed(1);
    const s2 = (q * 8).toFixed(1);
    const a1 = (0.16 + q * 0.44).toFixed(2);
    const a2 = (0.07 + q * 0.26).toFixed(2);
    const bw = (1.1 + q * 1.2).toFixed(2);
    return `border-width:${bw}px;box-shadow:0 0 ${b1}px ${s1}px rgba(34,197,94,${a1}), 0 0 ${b2}px ${s2}px rgba(52,211,153,${a2});`;
  }

  _scoreColor(score) {
    if (score >= 85) return "#22c55e";
    if (score >= 65) return "#f59e0b";
    return "#ef4444";
  }

  _labelColor(color) {
    if (!color) return "#38bdf8";
    if (color.startsWith("#")) return color;
    return LABEL_COLORS[color] || "#38bdf8";
  }

  async _toggleNode(node) {
    if (!node) return;
    const prevOn = node.is_on;
    const nextOn = !Boolean(prevOn);
    node.is_on = nextOn;
    node.primary_state_label = nextOn ? "Allumé" : "Éteint";
    for (const ent of node.entities || []) {
      if (ent.entity_id === node.primary_control_entity_id) {
        ent.is_on = nextOn;
        ent.state = nextOn ? "on" : "off";
        ent.friendly_value = this._fmtLiveState(ent.domain, ent.state, ent.unit, ent.device_class);
      }
    }
    this._render();

    try {
      if (node.primary_control_entity_id) {
        const dom = node.primary_control_domain || node.primary_control_entity_id.split(".")[0];
        let service = nextOn ? "turn_on" : "turn_off";
        if (dom === "lock") service = prevOn ? "unlock" : "lock";
        else if (dom === "cover") service = prevOn ? "close_cover" : "open_cover";
        else if (dom === "button") service = "press";
        await this._ws("domolink_matter/call_entity_action", {
          entity_id: node.primary_control_entity_id,
          service,
        });
      } else if (node.supports_on_off) {
        await this._ws("domolink_matter/set_node_on_off", {
          node_id: node.node_id,
          endpoint_id: node.on_off_endpoint || 1,
          action: nextOn ? "On" : "Off",
        });
      }
      this._showToast(`Commande envoyée à ${node.name}`);
      setTimeout(() => this._fetchDashboard(true), 1800);
    } catch (err) {
      node.is_on = prevOn;
      this._render();
      this._showToast(`Échec commande : ${err.message || err}`, true);
    }
  }

  async _callEntityAction(entityId, service, serviceData = {}) {
    try {
      await this._ws("domolink_matter/call_entity_action", {
        entity_id: entityId,
        service,
        service_data: serviceData,
      });
      this._showToast(`Action exécutée (${service})`);
      setTimeout(() => this._fetchDashboard(true), 1800);
    } catch (err) {
      this._showToast(`Erreur action : ${err.message || err}`, true);
    }
  }

  async _handleAction(action, nodeId, extra = {}) {
    try {
      if (action === "refresh") {
        await this._ws("domolink_matter/refresh");
        await this._fetchDashboard();
        this._showToast("Données Matter & Thread actualisées.");
      } else if (action === "identify") {
        await this._ws("domolink_matter/identify_node", {
          node_id: Number(nodeId),
          endpoint_id: Number(extra.endpoint || 1),
        });
        this._showToast(`LED d'identification déclenchée sur #${nodeId} (10s).`);
      } else if (action === "interview") {
        await this._ws("domolink_matter/interview_node", { node_id: Number(nodeId) });
        await this._fetchDashboard(true);
        this._showToast(`Ré-interview lancée sur #${nodeId}.`);
      } else if (action === "ping") {
        const attempts = Number(extra.attempts || 1);
        this._showToast(`Ping (${attempts}×) en cours sur #${nodeId}…`);
        const res = await this._ws("domolink_matter/ping_node", {
          node_id: Number(nodeId),
          attempts,
        });
        this._pingResult = { nodeId: Number(nodeId), attempts, result: res.result, ts: new Date().toLocaleTimeString() };
        const txt = JSON.stringify(res.result || {});
        this._showToast(`Ping #${nodeId} terminé : ${txt}`);
        this._render();
      } else if (action === "remove") {
        const ok = window.confirm(
          `Supprimer définitivement le nœud Matter #${nodeId} de Home Assistant ?\n(Idéal pour nettoyer un nœud fantôme hors ligne.)`
        );
        if (!ok) return;
        await this._ws("domolink_matter/remove_node", { node_id: Number(nodeId) });
        if (this._modalNodeId === Number(nodeId)) this._closeModal();
        await this._fetchDashboard(true);
        this._showToast(`Nœud #${nodeId} supprimé.`);
      } else if (action === "diagnostic") {
        const res = await this._ws("domolink_matter/get_diagnostic", { node_id: Number(nodeId) });
        const txt = JSON.stringify(res.diagnostic, null, 2);
        if (navigator.clipboard && navigator.clipboard.writeText) {
          await navigator.clipboard.writeText(txt);
          this._showToast(`Diagnostic JSON #${nodeId} copié dans le presse-papiers !`);
        } else {
          window.prompt("Copiez le diagnostic JSON :", txt);
        }
      } else if (action === "commissioning") {
        this._showToast(`Ouverture de la fenêtre Multi-Admin sur #${nodeId}…`);
        const res = await this._ws("domolink_matter/open_commissioning_window", {
          node_id: Number(nodeId),
          timeout: 300,
        });
        this._commissioning = res.commissioning || {};
        this._showToast(`Fenêtre Multi-Admin ouverte 5 min sur #${nodeId} !`);
        this._render();
      } else if (action === "remove_fabric") {
        const fidx = Number(extra.fabricIndex);
        const ok = window.confirm(
          `Retirer le fabric #${fidx} du nœud #${nodeId} ?\nAttention : ne supprimez pas le fabric Home Assistant si vous voulez garder le contrôle ici.`
        );
        if (!ok) return;
        await this._ws("domolink_matter/remove_fabric", {
          node_id: Number(nodeId),
          fabric_index: fidx,
        });
        await this._fetchDashboard(true);
        this._showToast(`Fabric #${fidx} supprimé sur #${nodeId}.`);
      } else if (action === "check_ota") {
        this._showToast(`Vérification OTA sur #${nodeId}…`);
        const res = await this._ws("domolink_matter/check_ota", { node_id: Number(nodeId) });
        this._otaResult = res.update || { none: true };
        await this._fetchDashboard(true);
        this._showToast(
          res.update
            ? `Mise à jour disponible : ${res.update.software_version_string || res.update.software_version}`
            : `Aucune mise à jour OTA disponible pour #${nodeId}.`
        );
      } else if (action === "install_ota") {
        const ver = extra.softwareVersion;
        const ok = window.confirm(
          `Lancer la mise à jour firmware${ver ? ` (${ver})` : ""} sur #${nodeId} avec Keep-Alive automatique ?`
        );
        if (!ok) return;
        await this._ws("domolink_matter/start_ota_keep_alive", {
          node_id: Number(nodeId),
        });
        await this._fetchDashboard(true);
        this._showToast(`🔥 MAJ firmware + Keep-Alive lancés sur #${nodeId} !`);
      } else if (action === "stop_keep_alive") {
        await this._ws("domolink_matter/stop_ota_keep_alive", {
          node_id: Number(nodeId),
        });
        await this._fetchDashboard(true);
        this._showToast(`Keep-Alive OTA arrêté sur #${nodeId}.`);
      }
    } catch (err) {
      this._showToast(`Échec (${action}) : ${err.message || err}`, true);
    }
  }

  async _saveProductImage(key, imageUrl) {
    try {
      await this._ws("domolink_matter/set_product_image", {
        key,
        image_url: imageUrl || "",
      });
      await this._fetchDashboard(true);
      this._showToast(imageUrl ? "Image produit enregistrée !" : "Image personnalisée réinitialisée.");
    } catch (err) {
      this._showToast(`Erreur image : ${err.message || err}`, true);
    }
  }

  _resizeImageFile(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => {
        const img = new Image();
        img.onload = () => {
          const max = 160;
          let w = img.width;
          let h = img.height;
          if (w > h) {
            if (w > max) {
              h = Math.round((h * max) / w);
              w = max;
            }
          } else if (h > max) {
            w = Math.round((w * max) / h);
            h = max;
          }
          const canvas = document.createElement("canvas");
          canvas.width = w;
          canvas.height = h;
          const ctx = canvas.getContext("2d");
          ctx.drawImage(img, 0, 0, w, h);
          resolve(canvas.toDataURL("image/webp", 0.85));
        };
        img.onerror = reject;
        img.src = reader.result;
      };
      reader.onerror = reject;
      reader.readAsDataURL(file);
    });
  }

  _filteredNodes() {
    const nodes = (this._data && this._data.nodes) || [];
    const q = this._search.trim().toLowerCase();
    const out = nodes.filter((n) => {
      if (this._filter === "online" && !n.available) return false;
      if (this._filter === "offline" && n.available) return false;
      if (this._filter === "thread" && n.transport !== "thread") return false;
      if (this._filter === "wifi" && n.transport !== "wifi") return false;
      if (this._filter === "battery" && !n.is_battery_powered) return false;
      if (this._filter === "alerts" && n.health_status === "ok") return false;
      if (this._filter === "ghost" && !n.is_ghost_duplicate) return false;
      if (this._areaFilter && (n.area || "__none__") !== this._areaFilter) return false;
      if (this._labelFilter && !(n.labels || []).some((l) => l.label_id === this._labelFilter)) return false;
      if (q) {
        const hay = `${n.name} ${n.model} ${n.manufacturer} ${n.area || ""} ${(n.labels || []).map((l) => l.name).join(" ")} #${n.node_id} ${n.device_category_label || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    if (this._sortBy === "name") out.sort((a, b) => a.name.localeCompare(b.name));
    else if (this._sortBy === "node_id") out.sort((a, b) => a.node_id - b.node_id);
    else if (this._sortBy === "area") out.sort((a, b) => (a.area || "zzz").localeCompare(b.area || "zzz"));
    else if (this._sortBy === "rssi") {
      const r = (x) => (x.thread ? x.thread.rssi_avg_dbm : x.wifi_rssi_dbm) ?? -999;
      out.sort((a, b) => r(b) - r(a));
    } else if (this._sortBy === "battery") {
      out.sort((a, b) => (a.battery_pct ?? 999) - (b.battery_pct ?? 999));
    } else if (this._sortBy === "reboots") {
      out.sort((a, b) => (b.reboot_count ?? -1) - (a.reboot_count ?? -1));
    }
    return out;
  }

  _renderOverview() {
    const d = this._data;
    const k = d.kpis || {};
    const score = d.audit_score ?? 100;
    const issues = d.audit_issues || [];
    const brs = d.border_routers || [];

    return `
      <div class="kpi-grid">
        <div class="kpi-card">
          <div class="kpi-label">Score Santé</div>
          <div class="kpi-val" style="color:${this._scoreColor(score)}">${score}<span class="kpi-sub">/100</span></div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">En ligne</div>
          <div class="kpi-val" style="color:#22c55e">${k.online ?? 0}<span class="kpi-sub">/${k.total ?? 0}</span></div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Hors ligne</div>
          <div class="kpi-val" style="color:${(k.offline || 0) > 0 ? "#f59e0b" : "#94a3b8"}">${k.offline ?? 0}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Thread</div>
          <div class="kpi-val" style="color:#38bdf8">${k.thread ?? 0}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Wi-Fi / LAN</div>
          <div class="kpi-val" style="color:#a78bfa">${k.wifi ?? 0}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Routeurs / BR</div>
          <div class="kpi-val" style="color:#2dd4bf">${k.routers ?? brs.length}</div>
        </div>
        <div class="kpi-card">
          <div class="kpi-label">Nœuds fantômes</div>
          <div class="kpi-val" style="color:${(k.ghosts || 0) > 0 ? "#ef4444" : "#22c55e"}">${k.ghosts ?? 0}</div>
        </div>
      </div>

      ${brs.length ? `
        <div class="section-card" style="margin-bottom:14px">
          <div class="section-head">
            <h3>📡 Routeurs de Bordure & Répéteurs Thread (${brs.length})</h3>
            <button class="btn-sm" data-goto-tab="routers">Voir les détails →</button>
          </div>
          <div class="br-strip">
            ${brs.map((br) => `
              <div class="br-chip">
                <span class="dot ${br.online ? "dot-on" : "dot-off"}"></span>
                <strong>${this._esc(br.name)}</strong>
                <span class="badge">${this._esc(br.role)}</span>
                ${br.channel != null ? `<span class="badge badge-thread">CH ${br.channel}</span>` : ""}
                ${br.rloc16 != null ? `<span class="badge">0x${br.rloc16.toString(16).toUpperCase().padStart(4, "0")}</span>` : ""}
                ${br.child_count > 0 ? `<span class="badge badge-ok">${br.child_count} enfant${br.child_count > 1 ? "s" : ""}</span>` : ""}
              </div>
            `).join("")}
          </div>
        </div>
      ` : ""}

      <div class="section-card">
        <div class="section-head">
          <h3>🩺 Audit Santé Matter & Thread (${issues.length})</h3>
        </div>
        ${
          issues.length === 0
            ? `<div class="empty-ok">✅ Aucune anomalie détectée sur vos appareils Matter et votre maillage Thread !</div>`
            : `<div class="issues-list">
                ${issues
                  .map(
                    (it) => `
                  <div class="issue-row sev-${this._esc(it.severity)}">
                    <div class="issue-body">
                      <div class="issue-title">${it.severity === "critical" ? "🔴" : it.severity === "warning" ? "🟡" : "🔵"} ${this._esc(it.title)}</div>
                      <div class="issue-detail">${this._esc(it.detail)}</div>
                      <div class="issue-rec">💡 ${this._esc(it.recommendation)}</div>
                    </div>
                    <div class="issue-actions">
                      ${
                        it.code === "ghost_duplicate" && it.node_id != null
                          ? `<button class="btn-danger" data-action="remove" data-node="${it.node_id}">🗑️ Supprimer #${it.node_id}</button>`
                          : it.node_id != null
                          ? `<button class="btn-sm" data-open-modal="${it.node_id}">🔍 Détails</button>
                             <button class="btn-sm" data-action="interview" data-node="${it.node_id}">🔄 Ré-interviewer</button>`
                          : ""
                      }
                    </div>
                  </div>`
                  )
                  .join("")}
              </div>`
        }
      </div>
    `;
  }

  _renderDeviceSwitch(n) {
    if (!n.supports_on_off && !n.primary_control_entity_id) return "";
    const dom = n.primary_control_domain || "switch";
    const isOn = Boolean(n.is_on);
    if (dom === "lock") {
      return `<button class="pwr-btn ${isOn ? "pwr-on" : ""}" data-toggle-node="${n.node_id}" title="Verrouiller / Déverrouiller">${isOn ? "🔒 Verrouillé" : "🔓 Déverrouillé"}</button>`;
    }
    if (dom === "cover") {
      return `<button class="pwr-btn ${isOn ? "pwr-on" : ""}" data-toggle-node="${n.node_id}" title="Ouvrir / Fermer">${isOn ? "🪟 Ouvert" : "🪟 Fermé"}</button>`;
    }
    return `
      <label class="switch-wrap" title="Allumer / Éteindre ${this._esc(n.name)}">
        <input type="checkbox" ${isOn ? "checked" : ""} data-toggle-node="${n.node_id}" />
        <span class="slider"></span>
      </label>
    `;
  }

  _renderDevices() {
    const allNodes = (this._data && this._data.nodes) || [];
    const areas = (this._data && this._data.areas) || [];
    const labels = (this._data && this._data.labels) || [];
    const nodes = this._filteredNodes();

    const filters = [
      ["all", `Tous (${allNodes.length})`],
      ["online", `En ligne (${allNodes.filter((n) => n.available).length})`],
      ["offline", `Hors ligne (${allNodes.filter((n) => !n.available).length})`],
      ["thread", `Thread (${allNodes.filter((n) => n.transport === "thread").length})`],
      ["wifi", `Wi-Fi (${allNodes.filter((n) => n.transport === "wifi").length})`],
      ["battery", `Sur pile (${allNodes.filter((n) => n.is_battery_powered).length})`],
      ["alerts", `Alertes (${allNodes.filter((n) => n.health_status !== "ok").length})`],
      ["ghost", `Fantômes (${allNodes.filter((n) => n.is_ghost_duplicate).length})`],
    ];

    return `
      <div class="toolbar">
        <input type="search" class="search-input" placeholder="Rechercher nom, pièce, étiquette, fabricant, #ID…" value="${this._esc(this._search)}" id="searchInput" />
        <select class="select-input" id="areaSelect">
          <option value="">📍 Toutes les pièces</option>
          ${areas.map((a) => `<option value="${this._esc(a)}" ${this._areaFilter === a ? "selected" : ""}>${this._esc(a)}</option>`).join("")}
          <option value="__none__" ${this._areaFilter === "__none__" ? "selected" : ""}>Sans pièce</option>
        </select>
        ${labels.length ? `
          <select class="select-input" id="labelSelect">
            <option value="">🏷️ Toutes les étiquettes</option>
            ${labels.map((l) => `<option value="${this._esc(l.label_id)}" ${this._labelFilter === l.label_id ? "selected" : ""}>${this._esc(l.name)}</option>`).join("")}
          </select>
        ` : ""}
        <select class="select-input" id="sortSelect">
          <option value="default" ${this._sortBy === "default" ? "selected" : ""}>Tri : Statut</option>
          <option value="name" ${this._sortBy === "name" ? "selected" : ""}>Tri : Nom</option>
          <option value="node_id" ${this._sortBy === "node_id" ? "selected" : ""}>Tri : Node ID</option>
          <option value="area" ${this._sortBy === "area" ? "selected" : ""}>Tri : Pièce</option>
          <option value="rssi" ${this._sortBy === "rssi" ? "selected" : ""}>Tri : Signal RSSI</option>
          <option value="battery" ${this._sortBy === "battery" ? "selected" : ""}>Tri : Batterie</option>
          <option value="reboots" ${this._sortBy === "reboots" ? "selected" : ""}>Tri : Reboots</option>
        </select>
      </div>
      <div class="filter-pills" style="margin-bottom:14px">
        ${filters
          .map(
            ([k, lbl]) =>
              `<button class="pill ${this._filter === k ? "active" : ""}" data-filter="${k}">${lbl}</button>`
          )
          .join("")}
      </div>

      <div class="nodes-grid">
        ${
          nodes.length === 0
            ? `<div class="empty-muted">Aucun appareil Matter ne correspond à ce filtre.</div>`
            : nodes.map((n) => this._renderNodeCard(n)).join("")
        }
      </div>
    `;
  }

  _renderNodeCard(n) {
    const th = n.thread;
    const rssi = th ? th.rssi_avg_dbm : n.wifi_rssi_dbm;
    const statusBadge = n.is_ghost_duplicate
      ? `<span class="badge badge-danger">👻 Fantôme (#${n.duplicate_of_node_id})</span>`
      : n.available
      ? `<span class="badge badge-ok">● En ligne</span>`
      : `<span class="badge badge-offline">○ Hors ligne</span>`;

    const entities = n.entities || [];
    const displayEntities = entities.slice(0, 6);
    const lightEnt = entities.find((e) => e.domain === "light" && e.attributes && e.attributes.brightness_pct != null);
    const climateEnt = entities.find((e) => e.domain === "climate" && e.attributes && e.attributes.temperature != null);

    const haloStyle = this._onlineHaloInlineStyle(n);
    return `
      <div class="node-card status-${this._esc(n.health_status)} ${n.is_ghost_duplicate ? "is-ghost" : n.available ? "is-online" : ""}" style="${haloStyle}">
        <div class="node-head">
          <div class="node-head-left">
            <img class="node-thumb" src="${this._esc(n.image_url || "")}" alt="" data-open-modal="${n.node_id}" data-modal-tab="expert" title="Cliquer pour personnaliser l'image" />
            <div class="node-title-wrap">
              <div class="node-name" data-open-modal="${n.node_id}" style="cursor:pointer">#${n.node_id} ${this._esc(n.name)}</div>
              <div class="node-sub">
                ${this._esc(n.manufacturer)} · ${this._esc(n.model)}${n.software_version ? ` (FW ${this._esc(n.software_version)})` : ""}
              </div>
              <div class="meta-pills">
                <span class="meta-area">📍 ${this._esc(n.area || "Sans pièce")}</span>
                <span class="meta-cat">${this._esc(n.device_category_label || "Matter")}</span>
                ${(n.labels || []).map((lb) => `<span class="label-chip" style="--lc:${this._labelColor(lb.color)}">🏷️ ${this._esc(lb.name)}</span>`).join("")}
              </div>
            </div>
          </div>
          <div class="node-head-right">
            ${
              n.ota_in_progress || n.ota_keep_alive_active
                ? `<button class="badge-maj-running" data-action="stop_keep_alive" data-node="${n.node_id}" title="Mise à jour en cours avec Keep-Alive actif — cliquer pour arrêter le Keep-Alive">⚡ MAJ${n.ota_progress_pct != null ? ` ${n.ota_progress_pct}%` : ""} · KA (${n.ota_keep_alive_pings || 0})</button>`
                : n.ota_update_available
                ? `<button class="badge-maj-fire" data-action="install_ota" data-node="${n.node_id}" data-ver="${this._esc(n.ota_target_version || "")}" title="Mise à jour firmware ${this._esc(n.ota_target_version || "")} disponible — cliquer pour lancer avec Keep-Alive">🔥 MAJ${n.ota_target_version ? ` ${this._esc(n.ota_target_version)}` : ""}</button>`
                : ""
            }
            ${this._renderDeviceSwitch(n)}
            ${statusBadge}
          </div>
        </div>

        ${displayEntities.length ? `
          <div class="entities-strip">
            ${displayEntities.map((e) => `
              <span class="ent-pill ${e.controllable ? "ent-ctrl" : ""}" title="${this._esc(e.entity_id)}">
                <span class="ent-name">${this._esc(e.name.replace(n.name, "").trim() || e.domain)}</span>
                <strong>${this._esc(e.friendly_value)}</strong>
              </span>
            `).join("")}
            ${entities.length > 6 ? `<span class="ent-pill" data-open-modal="${n.node_id}" style="cursor:pointer">+${entities.length - 6} entités</span>` : ""}
          </div>
        ` : ""}

        ${lightEnt ? `
          <div class="inline-slider">
            <span>💡 Luminosité</span>
            <input type="range" min="1" max="100" value="${lightEnt.attributes.brightness_pct}" data-entity-slider="${this._esc(lightEnt.entity_id)}" data-slider-kind="brightness" />
            <span>${lightEnt.attributes.brightness_pct}%</span>
          </div>
        ` : ""}

        ${climateEnt ? `
          <div class="inline-slider">
            <span>🌡️ Consigne</span>
            <button class="btn-xs" data-temp-step="-0.5" data-entity-id="${this._esc(climateEnt.entity_id)}" data-cur-temp="${climateEnt.attributes.temperature}">−</button>
            <strong>${climateEnt.attributes.temperature} °C</strong>
            <button class="btn-xs" data-temp-step="0.5" data-entity-id="${this._esc(climateEnt.entity_id)}" data-cur-temp="${climateEnt.attributes.temperature}">+</button>
          </div>
        ` : ""}

        <div class="node-badges">
          <span class="badge badge-${this._esc(n.transport)}">${this._esc(n.transport.toUpperCase())}${th && th.channel ? ` CH ${th.channel}` : ""}</span>
          ${n.primary_state_label && !displayEntities.length ? `<span class="badge">${this._esc(n.primary_state_label)}</span>` : ""}
          ${
            n.battery_pct != null
              ? `<span class="badge ${n.battery_pct <= 20 ? "badge-warn" : "badge-ok"}">🔋 ${n.battery_pct}%${n.battery_voltage_v ? ` (${n.battery_voltage_v}V)` : ""}${n.battery_type ? ` · ${this._esc(n.battery_type)}` : ""}</span>`
              : ""
          }
          ${
            rssi != null
              ? `<span class="badge" style="color:${this._signalColor(rssi)}">📶 ${rssi} dBm${th && th.lqi_out != null ? ` · LQI ${th.lqi_in ?? "?"}/${th.lqi_out}` : ""}</span>`
              : ""
          }
          ${n.is_icd ? `<span class="badge">💤 ICD ${Math.round((n.icd_idle_seconds || 1800) / 60)}m</span>` : ""}
          <span class="badge ${n.commissioned_fabrics >= 3 && n.is_battery_powered ? "badge-warn" : ""}">🔑 ${n.commissioned_fabrics} fabric${n.commissioned_fabrics > 1 ? "s" : ""}</span>
          ${n.ota_update_available && !n.ota_in_progress ? `<span class="badge-maj-fire" style="cursor:pointer" data-action="install_ota" data-node="${n.node_id}" data-ver="${this._esc(n.ota_target_version || "")}">🔥 MAJ ${this._esc(n.ota_target_version || "")}</span>` : ""}
        </div>

        <div class="node-meta">
          <span>Uptime : ${this._fmtUptime(n.uptime_seconds)} · Reboots : ${n.reboot_count ?? "—"}${n.boot_reason ? ` (${this._esc(n.boot_reason)})` : ""}</span>
          ${
            (n.fabrics || []).length
              ? `<span>Contrôleurs : ${(n.fabrics || []).map((f) => `${this._esc(f.vendor_name)}${f.label ? ` (${this._esc(f.label)})` : ""}`).join(", ")}</span>`
              : ""
          }
        </div>

        <div class="node-actions">
          <button class="btn-sm btn-accent" data-open-modal="${n.node_id}">🔍 Détails</button>
          ${n.supports_identify && n.available ? `<button class="btn-sm" data-action="identify" data-node="${n.node_id}" data-ep="${n.identify_endpoint || 1}">💡 Identifier</button>` : ""}
          <button class="btn-sm" data-action="interview" data-node="${n.node_id}">🔄 Interview</button>
          <button class="btn-sm" data-action="ping" data-node="${n.node_id}">📡 Ping</button>
          <button class="btn-sm" data-open-modal="${n.node_id}" data-modal-tab="multiadmin">🔑 Multi-Admin</button>
          <button class="btn-sm" data-action="diagnostic" data-node="${n.node_id}">📋 JSON</button>
          <button class="btn-danger-outline" data-action="remove" data-node="${n.node_id}" title="Supprimer ce nœud">🗑️</button>
        </div>
      </div>
    `;
  }

  _renderTopology() {
    const allNodes = (this._data && this._data.nodes) || [];
    const brs = (this._data && this._data.border_routers) || [];
    const areas = (this._data && this._data.areas) || [];
    const net = (this._data && this._data.thread_network) || {};

    let nodes = allNodes.filter((n) => {
      if (this._topoTransport === "thread" && n.transport !== "thread") return false;
      if (this._topoTransport === "wifi" && n.transport === "thread") return false;
      if (this._topoArea && (n.area || "__none__") !== this._topoArea) return false;
      return true;
    });

    const threadNodes = nodes.filter((n) => n.transport === "thread");
    const nonThreadNodes = nodes.filter((n) => n.transport !== "thread");

    // Build middle-layer gateways: Border Routers + Wi-Fi/LAN Gateway if needed
    const gateways = [];
    const threadBrs = brs.length
      ? brs
      : threadNodes.length
      ? [{ id: "inferred_default", name: "Routeur Thread", role: "Border Router", channel: net.channel, online: true, source: "inferred" }]
      : [];

    if (this._topoTransport !== "wifi") {
      for (const br of threadBrs) {
        const children = threadNodes.filter((n) => {
          if (br.node_id && n.node_id === br.node_id) return false;
          if (br.ext_addr && n.thread && String(n.thread.parent_ext_addr) === String(br.ext_addr)) return true;
          if (br.rloc16 != null && n.thread && n.thread.parent_rloc16 === br.rloc16) return true;
          return false;
        });
        gateways.push({ kind: "thread", br, children });
      }
      // Attach any unmatched thread nodes to first thread BR
      const assignedIds = new Set(gateways.flatMap((g) => g.children.map((c) => c.node_id)));
      const orphanThread = threadNodes.filter((n) => !assignedIds.has(n.node_id) && !threadBrs.some((b) => b.node_id === n.node_id));
      if (orphanThread.length && gateways.length) {
        gateways[0].children.push(...orphanThread);
      }
    }

    if (nonThreadNodes.length && this._topoTransport !== "thread") {
      gateways.push({
        kind: "wifi",
        br: {
          id: "wifi_lan_gw",
          name: "Réseau Wi-Fi / LAN",
          role: "Passerelle IP",
          brand: "IPv6 / mDNS",
          online: true,
          child_count: nonThreadNodes.length,
        },
        children: nonThreadNodes,
      });
    }

    // Dynamic node card sizing based on visible toggles
    const cardW = 300;
    let cardH = 56;
    if (this._topoShowMeta) cardH += 22;
    if (this._topoShowEntities) cardH += 22;
    const rowGap = 18;
    const totalLeafRows = Math.max(1, gateways.reduce((acc, g) => acc + Math.max(1, g.children.length), 0));
    const width = 1040;
    const height = Math.max(360, totalLeafRows * (cardH + rowGap) + 90);
    const hubX = 95;
    const hubY = height / 2;
    const gwX = 365;
    const leafX = 680;

    let linesSvg = "";
    let defsSvg = "";
    let gwSvg = "";
    let leavesSvg = "";

    let cursorY = 48;
    gateways.forEach((g) => {
      const count = Math.max(1, g.children.length);
      const blockH = count * (cardH + rowGap) - rowGap;
      const gy = cursorY + blockH / 2;
      const isWifi = g.kind === "wifi";
      const gwColor = isWifi ? "#a78bfa" : "#38bdf8";

      // Hub -> Gateway curved line
      linesSvg += `<path d="M${hubX + 46},${hubY} C${hubX + 120},${hubY} ${gwX - 110},${gy} ${gwX - 88},${gy}" fill="none" stroke="${gwColor}" stroke-width="2.2" opacity="0.7" />`;

      // Gateway box (detailed!)
      const br = g.br;
      const rlocHex = br.rloc16 != null ? `0x${br.rloc16.toString(16).toUpperCase().padStart(4, "0")}` : "";
      const sub1 = [br.role, br.channel != null ? `CH ${br.channel}` : "", br.pan_id || rlocHex].filter(Boolean).join(" · ");
      const sub2 = [br.brand, br.host ? br.host.replace(/^https?:\/\//, "") : "", `${g.children.length} app.`].filter(Boolean).join(" · ");

      gwSvg += `
        <g transform="translate(${gwX - 88},${gy - 36})" class="topo-gw">
          <rect width="176" height="72" rx="14" fill="#131c31" stroke="${gwColor}" stroke-width="2"/>
          <text x="12" y="22" fill="#f8fafc" font-size="11.5" font-weight="700">${this._esc((br.name || "Routeur").slice(0, 22))}</text>
          <text x="12" y="40" fill="${gwColor}" font-size="9.5" font-weight="600">${this._esc(sub1.slice(0, 28))}</text>
          <text x="12" y="57" fill="#94a3b8" font-size="9">${this._esc(sub2.slice(0, 30))}</text>
        </g>
      `;

      g.children.forEach((n, idx) => {
        const ly = cursorY + idx * (cardH + rowGap) + cardH / 2;
        const rssi = n.thread ? n.thread.rssi_avg_dbm : n.wifi_rssi_dbm;
        const lqi = n.thread && n.thread.lqi_out != null ? `LQI ${n.thread.lqi_out}` : "";
        const stroke = n.is_ghost_duplicate ? "#ef4444" : !n.available ? "#475569" : this._signalColor(rssi);
        const dash = n.available ? "" : 'stroke-dasharray="6 4"';

        linesSvg += `<path d="M${gwX + 88},${gy} C${gwX + 150},${gy} ${leafX - 75},${ly} ${leafX},${ly}" fill="none" stroke="${stroke}" stroke-width="2.2" ${dash} />`;
        const midX = (gwX + 88 + leafX) / 2;
        const midY = (gy + ly) / 2 - 5;
        const linkLbl = [rssi != null ? `${rssi} dBm` : "", lqi].filter(Boolean).join(" · ");
        if (linkLbl) {
          linesSvg += `<text x="${midX}" y="${midY}" text-anchor="middle" fill="${stroke}" font-size="10" font-weight="600">${this._esc(linkLbl)}</text>`;
        }

        const topY = ly - cardH / 2;
        const imgOffset = this._topoShowImages ? 52 : 12;
        const clipId = `clip_n_${n.node_id}`;
        if (this._topoShowImages) {
          defsSvg += `<clipPath id="${clipId}"><rect x="10" y="10" width="34" height="34" rx="8"/></clipPath>`;
        }

        const canSwitch = this._topoShowSwitch && (n.supports_on_off || n.primary_control_entity_id);
        const switchRightPad = canSwitch ? 56 : 12;
        const maxTitleChars = Math.max(14, Math.floor((cardW - imgOffset - switchRightPad) / 6.8));
        const titleTxt = `#${n.node_id} ${n.name}`.slice(0, maxTitleChars);

        let curLineY = 23;
        const cardStroke = n.is_ghost_duplicate ? "#ef4444" : n.available ? "#22c55e" : "#475569";
        const q = this._rssiStrength(rssi);
        const svgBlur = (2 + q * 10).toFixed(1);
        const svgAlpha = (0.18 + q * 0.55).toFixed(2);
        const svgSw = n.is_ghost_duplicate ? 2.5 : n.available ? (1.2 + q * 1.3).toFixed(2) : 1.4;
        const cardFilter = n.available && !n.is_ghost_duplicate ? `filter="drop-shadow(0 0 ${svgBlur}px rgba(34,197,94,${svgAlpha}))"` : "";
        let innerSvg = `
          <rect width="${cardW}" height="${cardH}" rx="12" fill="#0f172a" stroke="${cardStroke}" stroke-width="${svgSw}" ${cardFilter} />
          ${this._topoShowImages ? `<image href="${this._esc(n.image_url || "")}" x="10" y="10" width="34" height="34" clip-path="url(#${clipId})" preserveAspectRatio="xMidYMid slice"/>` : ""}
          <text x="${imgOffset}" y="${curLineY}" fill="#f1f5f9" font-size="11.5" font-weight="700">${this._esc(titleTxt)}</text>
        `;

        curLineY += 17;
        const statusTxt = `${n.available ? "● En ligne" : "○ Hors ligne"}${n.battery_pct != null ? ` · 🔋 ${n.battery_pct}%` : ""}${n.primary_state_label ? ` · ${n.primary_state_label}` : ""}`;
        innerSvg += `<text x="${imgOffset}" y="${curLineY}" fill="${n.available ? "#94a3b8" : "#f59e0b"}" font-size="9.8">${this._esc(statusTxt.slice(0, 38))}</text>`;

        if (this._topoShowMeta) {
          curLineY += 18;
          const lblTxt = (n.labels || []).map((l) => `🏷️${l.name}`).join(" ");
          const metaTxt = `📍 ${n.area || "Sans pièce"}${lblTxt ? " · " + lblTxt : ""}`;
          innerSvg += `<text x="${imgOffset}" y="${curLineY}" fill="#38bdf8" font-size="9.5">${this._esc(metaTxt.slice(0, 42))}</text>`;
        }

        if (this._topoShowEntities) {
          curLineY += 18;
          const ents = (n.entities || []).slice(0, 3).map((e) => `${e.friendly_value}`).join(" · ");
          const entTxt = ents || `${n.manufacturer} ${n.model}`;
          innerSvg += `<text x="${imgOffset}" y="${curLineY}" fill="#cbd5e1" font-size="9.5">${this._esc(entTxt.slice(0, 42))}</text>`;
        }

        if (canSwitch) {
          const on = Boolean(n.is_on);
          innerSvg += `
            <g class="topo-switch" data-topo-toggle="${n.node_id}" transform="translate(${cardW - 48}, 12)" style="cursor:pointer">
              <rect width="38" height="20" rx="10" fill="${on ? "#22c55e" : "#334155"}" stroke="${on ? "#4ade80" : "#475569"}" stroke-width="1"/>
              <circle cx="${on ? 28 : 10}" cy="10" r="7" fill="#ffffff"/>
            </g>
          `;
        }
        if (n.ota_update_available || n.ota_in_progress || n.ota_keep_alive_active) {
          const running = Boolean(n.ota_in_progress || n.ota_keep_alive_active);
          const majY = canSwitch ? 36 : 12;
          innerSvg += `
            <g class="${running ? "topo-maj-run" : "topo-maj-fire"}" data-topo-ota="${n.node_id}" data-ver="${this._esc(n.ota_target_version || "")}" transform="translate(${cardW - 60}, ${majY})" style="cursor:pointer">
              <rect width="50" height="19" rx="9.5" fill="${running ? "#ea580c" : "#dc2626"}" stroke="${running ? "#fb923c" : "#f87171"}" stroke-width="1.3"/>
              <text x="25" y="13" text-anchor="middle" fill="#ffffff" font-size="9.5" font-weight="800">${running ? "⚡ KA" : "🔥 MAJ"}</text>
            </g>
          `;
        }

        leavesSvg += `<g transform="translate(${leafX},${topY})" class="topo-node" data-topo-open="${n.node_id}" style="cursor:pointer">${innerSvg}</g>`;
      });

      cursorY += blockH + 34;
    });

    const scaledW = Math.round(width * this._topoZoom);
    const scaledH = Math.round(height * this._topoZoom);

    return `
      <div class="section-card">
        <div class="section-head" style="flex-wrap:wrap;gap:10px">
          <h3>🕸️ Topologie Réseau Matter & Thread</h3>
          <div class="topo-controls">
            <div class="filter-pills">
              <button class="pill ${this._topoTransport === "all" ? "active" : ""}" data-topo-tr="all">Tout</button>
              <button class="pill ${this._topoTransport === "thread" ? "active" : ""}" data-topo-tr="thread">Thread</button>
              <button class="pill ${this._topoTransport === "wifi" ? "active" : ""}" data-topo-tr="wifi">Wi-Fi / LAN</button>
            </div>
            <select class="select-input" id="topoAreaSelect">
              <option value="">📍 Toutes les pièces</option>
              ${areas.map((a) => `<option value="${this._esc(a)}" ${this._topoArea === a ? "selected" : ""}>${this._esc(a)}</option>`).join("")}
            </select>
            <div class="zoom-bar">
              <button class="btn-xs" data-zoom="-0.15">−</button>
              <span>${Math.round(this._topoZoom * 100)}%</span>
              <button class="btn-xs" data-zoom="0.15">+</button>
              <button class="btn-xs" data-zoom="reset">100%</button>
            </div>
          </div>
        </div>

        <div class="topo-toggles">
          <label><input type="checkbox" id="tgImg" ${this._topoShowImages ? "checked" : ""}/> 🖼️ Images</label>
          <label><input type="checkbox" id="tgMeta" ${this._topoShowMeta ? "checked" : ""}/> 📍 Pièces & Étiquettes</label>
          <label><input type="checkbox" id="tgEnt" ${this._topoShowEntities ? "checked" : ""}/> 📊 Entités live</label>
          <label><input type="checkbox" id="tgSw" ${this._topoShowSwitch ? "checked" : ""}/> ⚡ Switch ON/OFF</label>
          <span class="topo-legend">Vert ≥ -72 dBm · Bleu -73 à -82 · Jaune -83 à -86 · Rouge ≤ -87 · Cliquez sur un nœud pour les détails</span>
        </div>

        ${
          nodes.length === 0
            ? `<div class="empty-muted">Aucun nœud à afficher pour ce filtre.</div>`
            : `<div class="topo-wrap">
                <svg width="${scaledW}" height="${scaledH}" viewBox="0 0 ${width} ${height}">
                  <defs>${defsSvg}</defs>
                  ${linesSvg}
                  <g transform="translate(${hubX},${hubY})">
                    <circle r="46" fill="#0f172a" stroke="#38bdf8" stroke-width="2.5"/>
                    <text y="-6" text-anchor="middle" fill="#f8fafc" font-size="12" font-weight="700">Home Assistant</text>
                    <text y="11" text-anchor="middle" fill="#38bdf8" font-size="9.5">Matter Server</text>
                    ${net.channel != null ? `<text y="25" text-anchor="middle" fill="#94a3b8" font-size="8.5">Thread CH ${net.channel}</text>` : ""}
                  </g>
                  ${gwSvg}
                  ${leavesSvg}
                </svg>
              </div>`
        }
      </div>
    `;
  }

  _renderRouters() {
    const net = (this._data && this._data.thread_network) || {};
    const brs = (this._data && this._data.border_routers) || [];

    return `
      <div class="section-card" style="margin-bottom:14px">
        <div class="section-head"><h3>🌐 Paramètres du réseau Thread</h3></div>
        <div class="kpi-grid" style="margin-bottom:0">
          <div class="kpi-card"><div class="kpi-label">Réseau Thread</div><div class="kpi-val" style="font-size:18px">${this._esc(net.name || "Auto / Standard")}</div></div>
          <div class="kpi-card"><div class="kpi-label">Canal Radio</div><div class="kpi-val" style="color:#38bdf8">${net.channel ?? "—"}</div></div>
          <div class="kpi-card"><div class="kpi-label">PAN ID</div><div class="kpi-val" style="font-size:18px">${this._esc(net.pan_id || "—")}</div></div>
          <div class="kpi-card"><div class="kpi-label">API OTBR locale</div><div class="kpi-val" style="font-size:16px;color:${net.otbr_connected ? "#22c55e" : "#94a3b8"}">${net.otbr_connected ? "● Connectée" : "Non détectée"}</div></div>
        </div>
      </div>

      <div class="section-card">
        <div class="section-head"><h3>📡 Routeurs de Bordure & Répéteurs Thread (${brs.length})</h3></div>
        ${
          brs.length === 0
            ? `<div class="empty-muted">Aucun routeur de bordure ou répéteur Thread détecté pour le moment.</div>`
            : `<div class="nodes-grid">
                ${brs.map((br) => `
                  <div class="node-card status-ok">
                    <div class="node-head">
                      <div>
                        <div class="node-name">${this._esc(br.name)}</div>
                        <div class="node-sub">${this._esc(br.brand)} · Source : ${this._esc(br.source.toUpperCase())}</div>
                      </div>
                      <span class="badge ${br.online ? "badge-ok" : "badge-offline"}">${br.online ? "● En ligne" : "○ Hors ligne"}</span>
                    </div>
                    <div class="node-badges">
                      <span class="badge badge-thread">${this._esc(br.role)}</span>
                      ${br.is_preferred ? `<span class="badge badge-ok">★ Réseau préféré</span>` : ""}
                      ${br.channel != null ? `<span class="badge">Canal ${br.channel}</span>` : ""}
                      ${br.pan_id ? `<span class="badge">PAN ${this._esc(br.pan_id)}</span>` : ""}
                      ${br.rloc16 != null ? `<span class="badge">RLOC16 0x${br.rloc16.toString(16).toUpperCase().padStart(4, "0")}</span>` : ""}
                      <span class="badge badge-ok">${br.child_count} appareil${br.child_count > 1 ? "s" : ""} rattaché${br.child_count > 1 ? "s" : ""}</span>
                    </div>
                    <div class="node-meta">
                      ${br.host ? `<span>Hôte / IP : <code>${this._esc(br.host)}</code></span>` : ""}
                      ${br.ext_addr ? `<span>Adresse étendue : <code>${this._esc(br.ext_addr)}</code></span>` : ""}
                      ${br.ext_pan_id ? `<span>Ext PAN ID : <code>${this._esc(br.ext_pan_id)}</code></span>` : ""}
                      ${br.thread_version ? `<span>Version Thread : ${this._esc(br.thread_version)}</span>` : ""}
                      ${br.area ? `<span>Pièce : 📍 ${this._esc(br.area)}</span>` : ""}
                    </div>
                    ${br.node_id != null ? `<div class="node-actions"><button class="btn-sm btn-accent" data-open-modal="${br.node_id}">🔍 Ouvrir fiche nœud #${br.node_id}</button></div>` : ""}
                  </div>
                `).join("")}
              </div>`
        }
      </div>
    `;
  }

  _renderSparkline(history) {
    if (!history || history.length < 2) {
      return `<div class="empty-muted" style="padding:12px">Historique RSSI en cours d'acquisition (${(history || []).length} point)…</div>`;
    }
    const vals = history.map((h) => h.rssi).filter((v) => v != null);
    if (vals.length < 2) return "";
    const min = Math.min(...vals, -95);
    const max = Math.max(...vals, -45);
    const w = 420;
    const h = 72;
    const pts = history
      .map((pt, i) => {
        const x = Math.round((i / (history.length - 1)) * (w - 20) + 10);
        const norm = (pt.rssi - min) / Math.max(1, max - min);
        const y = Math.round(h - 12 - norm * (h - 24));
        return `${x},${y}`;
      })
      .join(" ");
    return `
      <svg width="100%" height="${h}" viewBox="0 0 ${w} ${h}" style="background:#0b1120;border-radius:8px;border:1px solid #1e293b">
        <polyline fill="none" stroke="#38bdf8" stroke-width="2.2" points="${pts}"/>
        <text x="8" y="14" fill="#94a3b8" font-size="9">${max} dBm</text>
        <text x="8" y="${h - 4}" fill="#94a3b8" font-size="9">${min} dBm</text>
        <text x="${w - 42}" y="${h - 4}" fill="#38bdf8" font-size="9">${vals[vals.length - 1]} dBm</text>
      </svg>
    `;
  }

  _renderModal() {
    if (this._modalNodeId == null) return "";
    const node =
      (this._modalDetails && this._modalDetails.node) ||
      ((this._data && this._data.nodes) || []).find((x) => x.node_id === this._modalNodeId);
    if (!node) return "";

    const endpoints = (this._modalDetails && this._modalDetails.endpoints) || [];
    const entities = node.entities || [];
    const th = node.thread;
    const modelKey = node.vendor_id != null && node.product_id != null ? `${node.vendor_id}:${node.product_id}` : `node:${node.node_id}`;

    let bodyHtml = "";
    if (this._modalTab === "entities") {
      bodyHtml = `
        <div class="modal-section">
          <h4>🎛️ Entités Home Assistant (${entities.length})</h4>
          ${
            entities.length === 0
              ? `<div class="empty-muted">Aucune entité HA associée trouvée. Vérifiez que l'appareil est bien lié dans l'intégration Matter.</div>`
              : `<div class="ent-table">
                  ${entities.map((e) => {
                    let ctrl = "";
                    if (e.domain === "switch" || e.domain === "light" || e.domain === "fan") {
                      ctrl = `<label class="switch-wrap"><input type="checkbox" ${e.is_on ? "checked" : ""} data-ent-toggle="${this._esc(e.entity_id)}"/><span class="slider"></span></label>`;
                    } else if (e.domain === "lock") {
                      ctrl = `<button class="btn-sm" data-ent-svc="${e.is_on ? "unlock" : "lock"}" data-ent-id="${this._esc(e.entity_id)}">${e.is_on ? "🔓 Déverrouiller" : "🔒 Verrouiller"}</button>`;
                    } else if (e.domain === "cover") {
                      ctrl = `<button class="btn-xs" data-ent-svc="open_cover" data-ent-id="${this._esc(e.entity_id)}">▲</button>
                              <button class="btn-xs" data-ent-svc="stop_cover" data-ent-id="${this._esc(e.entity_id)}">■</button>
                              <button class="btn-xs" data-ent-svc="close_cover" data-ent-id="${this._esc(e.entity_id)}">▼</button>`;
                    } else if (e.domain === "button") {
                      ctrl = `<button class="btn-sm" data-ent-svc="press" data-ent-id="${this._esc(e.entity_id)}">▶ Appuyer</button>`;
                    }
                    return `
                      <div class="ent-row">
                        <div>
                          <div class="ent-row-name">${this._esc(e.name)}</div>
                          <div class="ent-row-id">${this._esc(e.entity_id)} · ${this._esc(e.domain)}</div>
                        </div>
                        <div class="ent-row-right">
                          <span class="badge">${this._esc(e.friendly_value)}</span>
                          ${ctrl}
                        </div>
                      </div>
                    `;
                  }).join("")}
                </div>`
          }
        </div>
      `;
    } else if (this._modalTab === "radio") {
      bodyHtml = `
        <div class="modal-section">
          <h4>📈 Historique Signal RSSI</h4>
          ${this._renderSparkline(node.rssi_history)}
        </div>
        ${th ? `
          <div class="modal-section">
            <h4>🕸️ Diagnostics Thread (Cluster 0/53)</h4>
            <div class="info-grid">
              <div><span>Canal</span><strong>${th.channel ?? "—"}</strong></div>
              <div><span>Rôle</span><strong>${this._esc(th.routing_role)}</strong></div>
              <div><span>RSSI moyen / dernier</span><strong>${th.rssi_avg_dbm ?? "—"} / ${th.rssi_last_dbm ?? "—"} dBm</strong></div>
              <div><span>LQI entrant / sortant</span><strong>${th.lqi_in ?? "—"} / ${th.lqi_out ?? "—"}</strong></div>
              <div><span>Paquets TX / erreurs</span><strong>${th.tx_total ?? "—"} / ${th.tx_err ?? 0}</strong></div>
              <div><span>Paquets RX / erreurs</span><strong>${th.rx_total ?? "—"} / ${th.rx_err ?? 0}</strong></div>
            </div>
            ${(th.neighbors || []).length ? `
              <h4 style="margin-top:12px">Voisins Thread (${th.neighbors.length})</h4>
              <div class="ent-table">
                ${th.neighbors.map((nb) => `
                  <div class="ent-row">
                    <div><code>RLOC16 0x${(nb.rloc16 || 0).toString(16).toUpperCase().padStart(4, "0")}</code> · <code>${this._esc(nb.ext_addr || "—")}</code></div>
                    <div>RSSI ${nb.rssi_avg_dbm ?? "—"} dBm · LQI ${nb.lqi_in ?? "?"}/${nb.lqi_out ?? "?"}</div>
                  </div>
                `).join("")}
              </div>
            ` : ""}
          </div>
        ` : `
          <div class="modal-section">
            <h4>📶 Diagnostics Wi-Fi / LAN</h4>
            <div class="info-grid">
              <div><span>Transport</span><strong>${this._esc(node.transport.toUpperCase())}</strong></div>
              <div><span>RSSI Wi-Fi</span><strong>${node.wifi_rssi_dbm != null ? `${node.wifi_rssi_dbm} dBm` : "—"}</strong></div>
              <div><span>Uptime</span><strong>${this._fmtUptime(node.uptime_seconds)}</strong></div>
              <div><span>Reboots</span><strong>${node.reboot_count ?? "—"} (${this._esc(node.boot_reason || "—")})</strong></div>
            </div>
          </div>
        `}
        <div class="modal-section">
          <h4>📡 Test de portée (Ping continu) & Firmware OTA</h4>
          <div style="display:flex;gap:8px;flex-wrap:wrap;margin-bottom:8px">
            <button class="btn-sm" data-action="ping" data-node="${node.node_id}" data-attempts="3">📡 Ping 3×</button>
            <button class="btn-sm" data-action="ping" data-node="${node.node_id}" data-attempts="5">📡 Ping 5×</button>
            <button class="btn-sm btn-accent" data-action="check_ota" data-node="${node.node_id}">⬆️ Vérifier OTA</button>
            ${node.ota_update_available ? `<button class="btn-sm" style="background:#16a34a;color:#fff" data-action="install_ota" data-node="${node.node_id}" data-ver="${this._esc(node.ota_target_version || "")}">⬇️ Installer ${this._esc(node.ota_target_version || "")}</button>` : ""}
          </div>
          ${this._pingResult && this._pingResult.nodeId === node.node_id ? `<pre class="code-box">${this._esc(JSON.stringify(this._pingResult, null, 2))}</pre>` : ""}
          ${this._otaResult ? `<pre class="code-box">${this._esc(JSON.stringify(this._otaResult, null, 2))}</pre>` : ""}
        </div>
      `;
    } else if (this._modalTab === "multiadmin") {
      bodyHtml = `
        <div class="modal-section">
          <h4>🔑 Contrôleurs appairés (${node.commissioned_fabrics}/${node.supported_fabrics || "?"} fabrics)</h4>
          <div class="ent-table">
            ${(node.fabrics || []).map((f) => `
              <div class="ent-row">
                <div>
                  <strong>${this._esc(f.vendor_name)}</strong> ${f.label ? `(${this._esc(f.label)})` : ""}
                  <div class="ent-row-id">Fabric Index #${f.fabric_index} · Vendor ID ${f.vendor_id ?? "?"}</div>
                </div>
                <button class="btn-danger-outline" data-action="remove_fabric" data-node="${node.node_id}" data-fidx="${f.fabric_index}">Retirer</button>
              </div>
            `).join("")}
          </div>
          <div style="margin-top:14px">
            <button class="btn-primary" data-action="commissioning" data-node="${node.node_id}">🔗 Ouvrir fenêtre de partage Multi-Admin (5 min)</button>
          </div>
          ${this._commissioning ? `
            <div class="comm-box">
              <div><strong>Code manuel d'appairage :</strong> <code>${this._esc(this._commissioning.setup_manual_code || "—")}</code></div>
              <div><strong>Code PIN :</strong> <code>${this._esc(this._commissioning.setup_pin_code || "—")}</code></div>
              <div><strong>Chaîne QR Matter :</strong> <code>${this._esc(this._commissioning.setup_qr_code || "—")}</code></div>
              <div class="ent-row-id">Valide 5 minutes — saisissez le code manuel dans Apple Home, Google Home ou Alexa.</div>
            </div>
          ` : ""}
        </div>
      `;
    } else if (this._modalTab === "expert") {
      bodyHtml = `
        <div class="modal-section">
          <h4>🖼️ Image produit personnalisée</h4>
          <div style="display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin-bottom:10px">
            <img src="${this._esc(node.image_url || "")}" style="width:56px;height:56px;border-radius:10px;border:1px solid #334155;object-fit:cover;background:#0b1120"/>
            <div style="flex:1;min-width:220px">
              <input type="text" id="imgUrlInput" class="search-input" style="width:100%;margin-bottom:6px" placeholder="https://... ou importez une image locale ci-dessous" value="${node.image_source === "custom" ? this._esc(node.image_url || "") : ""}" />
              <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
                <input type="file" id="imgFileInput" accept="image/*" style="font-size:12px;color:#94a3b8"/>
                <select id="imgScopeSelect" class="select-input">
                  <option value="${this._esc(modelKey)}">Pour tout ce modèle (${this._esc(modelKey)})</option>
                  <option value="node:${node.node_id}">Pour cet appareil seul (#${node.node_id})</option>
                </select>
                <button class="btn-sm btn-accent" id="saveImgBtn">💾 Enregistrer</button>
                <button class="btn-sm" id="resetImgBtn">↩️ Réinitialiser</button>
              </div>
            </div>
          </div>
          ${node.dcl_product_url ? `<div class="ent-row-id">🌐 Fiche CSA DCL : <a href="${this._esc(node.dcl_product_url)}" target="_blank" rel="noopener" style="color:#38bdf8">${this._esc(node.dcl_product_url)}</a></div>` : ""}
        </div>

        <div class="modal-section">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px">
            <h4>🔬 Inspecteur de Clusters Matter (${node.endpoint_count} endpoints · ${node.cluster_count} clusters)</h4>
            <button class="btn-sm" data-action="diagnostic" data-node="${node.node_id}">📋 Copier JSON anonymisé</button>
          </div>
          ${
            this._modalLoading
              ? `<div class="empty-muted">Chargement des clusters…</div>`
              : endpoints.map((ep) => `
                  <details class="ep-details" ${ep.endpoint_id <= 1 ? "open" : ""}>
                    <summary>Endpoint #${ep.endpoint_id} (${ep.clusters.length} clusters)</summary>
                    ${ep.clusters.map((cl) => `
                      <details class="cl-details">
                        <summary>Cluster ${cl.cluster_id} — ${this._esc(cl.cluster_name)} (${cl.attributes.length})</summary>
                        <div class="attr-list">
                          ${cl.attributes.map((a) => `
                            <div class="attr-row"><code>${this._esc(a.path)}</code><span>${this._esc(typeof a.value === "object" ? JSON.stringify(a.value) : String(a.value))}</span></div>
                          `).join("")}
                        </div>
                      </details>
                    `).join("")}
                  </details>
                `).join("")
          }
        </div>
      `;
    }

    return `
      <div class="modal-backdrop" id="modalBackdrop">
        <div class="modal-box">
          <div class="modal-head">
            <div style="display:flex;gap:12px;align-items:center">
              <img class="node-thumb" src="${this._esc(node.image_url || "")}" alt=""/>
              <div>
                <div class="node-name">#${node.node_id} ${this._esc(node.name)}</div>
                <div class="node-sub">${this._esc(node.manufacturer)} · ${this._esc(node.model)} · Matter ${this._esc(node.matter_version || "?")} · FW ${this._esc(node.software_version || "?")}</div>
                <div class="meta-pills">
                  <span class="meta-area">📍 ${this._esc(node.area || "Sans pièce")}</span>
                  ${(node.labels || []).map((lb) => `<span class="label-chip" style="--lc:${this._labelColor(lb.color)}">🏷️ ${this._esc(lb.name)}</span>`).join("")}
                </div>
              </div>
            </div>
            <div style="display:flex;gap:10px;align-items:center">
              ${this._renderDeviceSwitch(node)}
              <button class="btn-sm" id="closeModalBtn">✕ Fermer</button>
            </div>
          </div>

          <div class="modal-tabs">
            <button class="tab-btn ${this._modalTab === "entities" ? "active" : ""}" data-mtab="entities">🎛️ Entités (${entities.length})</button>
            <button class="tab-btn ${this._modalTab === "radio" ? "active" : ""}" data-mtab="radio">📶 Radio & OTA</button>
            <button class="tab-btn ${this._modalTab === "multiadmin" ? "active" : ""}" data-mtab="multiadmin">🔑 Multi-Admin (${node.commissioned_fabrics})</button>
            <button class="tab-btn ${this._modalTab === "expert" ? "active" : ""}" data-mtab="expert">🔬 Expert & Image</button>
          </div>

          <div class="modal-body">${bodyHtml}</div>
        </div>
      </div>
    `;
  }

  _render() {
    const d = this._data;
    const net = (d && d.thread_network) || {};
    const body = !d
      ? `<div class="empty-muted">${this._loading ? "Connexion au serveur Matter…" : "Aucune donnée disponible."}</div>`
      : this._tab === "overview"
      ? this._renderOverview()
      : this._tab === "devices"
      ? this._renderDevices()
      : this._tab === "topology"
      ? this._renderTopology()
      : this._renderRouters();

    this.shadowRoot.innerHTML = `
      <style>
        :host { display:block; min-height:100vh; background:#0b1120; color:#e2e8f0; font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif; padding:20px; box-sizing:border-box; }
        * { box-sizing:border-box; }
        .wrap { max-width:1360px; margin:0 auto; }
        .header { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; margin-bottom:18px; }
        .brand { display:flex; align-items:center; gap:12px; }
        .brand-icon { width:40px; height:40px; border-radius:12px; background:linear-gradient(135deg,#0284c7,#38bdf8); display:flex; align-items:center; justify-content:center; font-size:20px; box-shadow:0 4px 16px rgba(56,189,248,.35); }
        .brand h1 { margin:0; font-size:20px; font-weight:700; color:#f8fafc; }
        .brand-sub { font-size:12px; color:#94a3b8; }
        .ver-pill { background:#1e293b; color:#38bdf8; border:1px solid #334155; padding:2px 8px; border-radius:999px; font-size:11px; font-weight:600; margin-left:6px; }
        .tabs { display:flex; gap:8px; margin-bottom:18px; flex-wrap:wrap; }
        .tab-btn { background:#111a2e; color:#cbd5e1; border:1px solid #1e293b; padding:9px 15px; border-radius:10px; cursor:pointer; font-size:13px; font-weight:600; transition:.15s; }
        .tab-btn.active { background:#0284c7; color:#fff; border-color:#38bdf8; }
        .tab-btn:hover:not(.active) { background:#1e293b; }
        .btn-primary { background:#0284c7; color:#fff; border:none; padding:9px 16px; border-radius:10px; cursor:pointer; font-weight:600; font-size:13px; }
        .btn-sm { background:#1e293b; color:#e2e8f0; border:1px solid #334155; padding:5px 10px; border-radius:8px; cursor:pointer; font-size:12px; font-weight:500; }
        .btn-sm:hover { background:#334155; }
        .btn-accent { border-color:#0284c7; color:#38bdf8; }
        .btn-xs { background:#1e293b; color:#e2e8f0; border:1px solid #334155; padding:3px 8px; border-radius:6px; cursor:pointer; font-size:12px; }
        .btn-danger { background:#dc2626; color:#fff; border:none; padding:6px 12px; border-radius:8px; cursor:pointer; font-size:12px; font-weight:600; }
        .btn-danger-outline { background:transparent; color:#f87171; border:1px solid #7f1d1d; padding:5px 9px; border-radius:8px; cursor:pointer; font-size:12px; }
        .btn-danger-outline:hover { background:#7f1d1d; color:#fff; }
        .kpi-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(140px,1fr)); gap:12px; margin-bottom:18px; }
        .kpi-card { background:#111a2e; border:1px solid #1e293b; border-radius:14px; padding:14px 16px; }
        .kpi-label { font-size:11px; text-transform:uppercase; letter-spacing:.05em; color:#94a3b8; margin-bottom:6px; }
        .kpi-val { font-size:26px; font-weight:700; color:#f8fafc; }
        .kpi-sub { font-size:14px; color:#64748b; font-weight:500; }
        .section-card { background:#111a2e; border:1px solid #1e293b; border-radius:16px; padding:18px; }
        .section-head { display:flex; justify-content:space-between; align-items:center; margin-bottom:14px; }
        .section-head h3 { margin:0; font-size:16px; color:#f8fafc; }
        .br-strip { display:flex; gap:8px; flex-wrap:wrap; }
        .br-chip { display:flex; align-items:center; gap:6px; background:#0f172a; border:1px solid #1e293b; border-radius:10px; padding:7px 10px; font-size:12px; }
        .dot { width:8px; height:8px; border-radius:50%; display:inline-block; }
        .dot-on { background:#22c55e; } .dot-off { background:#64748b; }
        .issues-list { display:flex; flex-direction:column; gap:10px; }
        .issue-row { display:flex; justify-content:space-between; align-items:center; gap:14px; padding:14px; border-radius:12px; background:#0f172a; border-left:4px solid #38bdf8; flex-wrap:wrap; }
        .issue-row.sev-critical { border-left-color:#ef4444; background:rgba(127,29,29,.22); }
        .issue-row.sev-warning { border-left-color:#f59e0b; background:rgba(120,53,15,.18); }
        .issue-actions { display:flex; gap:6px; flex-wrap:wrap; }
        .issue-title { font-weight:700; font-size:14px; margin-bottom:4px; }
        .issue-detail { font-size:13px; color:#cbd5e1; margin-bottom:4px; }
        .issue-rec { font-size:12px; color:#38bdf8; }
        .empty-ok { padding:20px; text-align:center; color:#22c55e; font-weight:600; }
        .empty-muted { padding:24px; text-align:center; color:#94a3b8; font-size:13px; }
        .toolbar { display:flex; gap:10px; flex-wrap:wrap; margin-bottom:10px; align-items:center; }
        .search-input, .select-input { background:#111a2e; border:1px solid #334155; color:#f8fafc; padding:8px 12px; border-radius:10px; font-size:13px; }
        .search-input { min-width:240px; flex:1; }
        .filter-pills { display:flex; gap:6px; flex-wrap:wrap; }
        .pill { background:#111a2e; color:#94a3b8; border:1px solid #1e293b; padding:5px 11px; border-radius:999px; cursor:pointer; font-size:12px; font-weight:600; }
        .pill.active { background:#0284c7; color:#fff; border-color:#38bdf8; }
        .nodes-grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(370px,1fr)); gap:14px; }
        .node-card { background:#111a2e; border:1px solid #1e293b; border-radius:14px; padding:15px; display:flex; flex-direction:column; gap:10px; transition: border-color .2s, box-shadow .2s; }
        .node-card.status-offline { border-color:#475569; opacity:.92; box-shadow:none; }
        .node-card.is-online { border-color:#22c55e; box-shadow: 0 0 12px rgba(34,197,94,.28), 0 0 24px rgba(52,211,153,.14); }
        .node-card.is-ghost { border-color:#ef4444; box-shadow: 0 0 12px rgba(239,68,68,.36); }
        .node-head { display:flex; justify-content:space-between; gap:10px; align-items:flex-start; }
        .node-head-left { display:flex; gap:10px; align-items:flex-start; min-width:0; }
        .node-head-right { display:flex; flex-direction:column; align-items:flex-end; gap:6px; flex-shrink:0; }
        .node-thumb { width:46px; height:46px; border-radius:11px; object-fit:cover; background:#0b1120; border:1px solid #1e293b; flex-shrink:0; cursor:pointer; }
        .node-name { font-weight:700; font-size:14.5px; color:#f8fafc; }
        .node-sub { font-size:12px; color:#94a3b8; margin-top:2px; }
        .meta-pills { display:flex; gap:5px; flex-wrap:wrap; margin-top:5px; }
        .meta-area { font-size:11px; color:#38bdf8; background:#0c4a6e55; border:1px solid #0369a1; padding:1px 7px; border-radius:999px; }
        .meta-cat { font-size:11px; color:#94a3b8; background:#1e293b; padding:1px 7px; border-radius:999px; }
        .label-chip { font-size:11px; color:#f8fafc; background:color-mix(in srgb, var(--lc) 25%, #0f172a); border:1px solid var(--lc); padding:1px 7px; border-radius:999px; }
        .entities-strip { display:flex; gap:6px; flex-wrap:wrap; background:#0b1120; padding:8px; border-radius:10px; border:1px solid #1e293b; }
        .ent-pill { font-size:11.5px; background:#111a2e; border:1px solid #1e293b; border-radius:8px; padding:3px 8px; display:inline-flex; gap:5px; align-items:center; }
        .ent-pill.ent-ctrl { border-color:#0369a1; }
        .ent-name { color:#94a3b8; }
        .inline-slider { display:flex; align-items:center; gap:8px; font-size:12px; color:#cbd5e1; background:#0f172a; padding:6px 10px; border-radius:9px; }
        .inline-slider input[type=range] { flex:1; accent-color:#38bdf8; }
        .node-badges { display:flex; gap:6px; flex-wrap:wrap; }
        .badge { background:#1e293b; color:#e2e8f0; padding:3px 8px; border-radius:999px; font-size:11px; font-weight:600; }
        .badge-ok { background:rgba(34,197,94,.16); color:#4ade80; }
        .badge-warn { background:rgba(245,158,11,.18); color:#fbbf24; }
        .badge-danger { background:rgba(239,68,68,.2); color:#f87171; }
        .badge-offline { background:rgba(100,116,139,.25); color:#94a3b8; }
        .badge-thread { background:rgba(56,189,248,.16); color:#38bdf8; }
        .badge-wifi { background:rgba(167,139,250,.18); color:#c4b5fd; }
        @keyframes fireHalo {
          0%, 100% { box-shadow: 0 0 6px rgba(239,68,68,.75), 0 0 14px rgba(249,115,22,.55), 0 0 22px rgba(251,191,36,.3); transform: scale(1); }
          50% { box-shadow: 0 0 10px rgba(239,68,68,1), 0 0 22px rgba(249,115,22,.85), 0 0 32px rgba(251,191,36,.55); transform: scale(1.04); }
        }
        @keyframes svgFirePulse {
          0%, 100% { filter: drop-shadow(0 0 4px #ef4444) drop-shadow(0 0 8px #f97316); }
          50% { filter: drop-shadow(0 0 8px #ef4444) drop-shadow(0 0 14px #fbbf24); }
        }
        .badge-maj-fire {
          background: linear-gradient(135deg, #dc2626, #ea580c);
          color: #ffffff;
          border: 1px solid #fca5a5;
          padding: 4px 10px;
          border-radius: 999px;
          font-size: 11px;
          font-weight: 800;
          letter-spacing: .04em;
          cursor: pointer;
          animation: fireHalo 1.6s ease-in-out infinite;
        }
        .badge-maj-running {
          background: linear-gradient(135deg, #ea580c, #f59e0b);
          color: #ffffff;
          border: 1px solid #fde68a;
          padding: 4px 10px;
          border-radius: 999px;
          font-size: 11px;
          font-weight: 800;
          cursor: pointer;
          animation: fireHalo 1.1s ease-in-out infinite;
        }
        .topo-maj-fire, .topo-maj-run { animation: svgFirePulse 1.5s ease-in-out infinite; }
        .node-meta { font-size:11.5px; color:#94a3b8; display:flex; flex-direction:column; gap:3px; }
        .node-actions { display:flex; gap:6px; flex-wrap:wrap; margin-top:auto; padding-top:4px; }
        .switch-wrap { position:relative; display:inline-block; width:40px; height:22px; cursor:pointer; }
        .switch-wrap input { opacity:0; width:0; height:0; }
        .slider { position:absolute; inset:0; background:#334155; border-radius:999px; transition:.2s; }
        .slider:before { content:""; position:absolute; height:16px; width:16px; left:3px; bottom:3px; background:#fff; border-radius:50%; transition:.2s; }
        .switch-wrap input:checked + .slider { background:#22c55e; }
        .switch-wrap input:checked + .slider:before { transform:translateX(18px); }
        .pwr-btn { background:#1e293b; color:#e2e8f0; border:1px solid #334155; padding:4px 9px; border-radius:8px; cursor:pointer; font-size:11px; font-weight:600; }
        .pwr-btn.pwr-on { background:rgba(34,197,94,.2); border-color:#22c55e; color:#4ade80; }
        .topo-controls { display:flex; gap:8px; align-items:center; flex-wrap:wrap; }
        .zoom-bar { display:flex; align-items:center; gap:6px; font-size:12px; color:#cbd5e1; }
        .topo-toggles { display:flex; gap:14px; flex-wrap:wrap; align-items:center; font-size:12px; color:#cbd5e1; margin-bottom:12px; padding:8px 12px; background:#0b1120; border-radius:10px; border:1px solid #1e293b; }
        .topo-toggles label { display:inline-flex; gap:5px; align-items:center; cursor:pointer; }
        .topo-legend { margin-left:auto; font-size:11px; color:#64748b; }
        .topo-wrap { overflow:auto; background:#070c18; border-radius:12px; border:1px solid #1e293b; padding:10px; max-height:72vh; }
        .modal-backdrop { position:fixed; inset:0; background:rgba(2,6,23,.78); display:flex; align-items:center; justify-content:center; z-index:999; padding:16px; }
        .modal-box { background:#0f172a; border:1px solid #334155; border-radius:16px; width:min(820px,96vw); max-height:90vh; display:flex; flex-direction:column; overflow:hidden; box-shadow:0 20px 60px rgba(0,0,0,.6); }
        .modal-head { display:flex; justify-content:space-between; align-items:center; gap:12px; padding:16px 18px; border-bottom:1px solid #1e293b; }
        .modal-tabs { display:flex; gap:6px; padding:10px 18px; border-bottom:1px solid #1e293b; flex-wrap:wrap; background:#0b1120; }
        .modal-body { padding:16px 18px; overflow:auto; display:flex; flex-direction:column; gap:14px; }
        .modal-section h4 { margin:0 0 10px 0; font-size:14px; color:#f8fafc; }
        .ent-table { display:flex; flex-direction:column; gap:8px; }
        .ent-row { display:flex; justify-content:space-between; align-items:center; gap:10px; background:#111a2e; border:1px solid #1e293b; border-radius:10px; padding:9px 12px; flex-wrap:wrap; }
        .ent-row-name { font-weight:600; font-size:13px; }
        .ent-row-id { font-size:11px; color:#94a3b8; }
        .ent-row-right { display:flex; gap:8px; align-items:center; }
        .info-grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:8px; }
        .info-grid > div { background:#111a2e; border:1px solid #1e293b; border-radius:10px; padding:8px 10px; display:flex; flex-direction:column; gap:3px; font-size:12px; }
        .info-grid span { color:#94a3b8; font-size:11px; }
        .comm-box { margin-top:12px; background:#0b1120; border:1px solid #0284c7; border-radius:10px; padding:12px; display:flex; flex-direction:column; gap:6px; font-size:13px; }
        .code-box { background:#0b1120; border:1px solid #1e293b; border-radius:8px; padding:10px; font-size:11.5px; overflow:auto; max-height:180px; color:#38bdf8; }
        .ep-details { background:#111a2e; border:1px solid #1e293b; border-radius:10px; padding:8px 10px; margin-bottom:8px; }
        .ep-details summary { cursor:pointer; font-weight:600; font-size:13px; }
        .cl-details { margin:6px 0 0 12px; background:#0b1120; border:1px solid #1e293b; border-radius:8px; padding:6px 9px; }
        .cl-details summary { cursor:pointer; font-size:12px; color:#38bdf8; }
        .attr-list { margin-top:6px; display:flex; flex-direction:column; gap:4px; }
        .attr-row { display:flex; justify-content:space-between; gap:10px; font-size:11.5px; border-top:1px solid #1e293b; padding-top:4px; }
        .attr-row code { color:#94a3b8; }
        .attr-row span { color:#e2e8f0; word-break:break-all; text-align:right; }
        .toast { position:fixed; bottom:20px; right:20px; background:#0284c7; color:#fff; padding:11px 16px; border-radius:10px; font-size:13px; font-weight:600; box-shadow:0 8px 24px rgba(0,0,0,.45); z-index:1100; }
        .toast.err { background:#dc2626; }
      </style>

      <div class="wrap">
        <div class="header">
          <div class="brand">
            <div class="brand-icon">💠</div>
            <div>
              <h1>DomoLink Matter <span class="ver-pill">v${this._esc((d && d.version) || "2.0.0")}</span></h1>
              <div class="brand-sub">
                Supervision Matter & Thread 100 % locale · ${this._esc((d && d.ws_url) || "")}
                ${net.channel != null ? ` · Thread CH ${net.channel}` : ""}${net.name ? ` (${this._esc(net.name)})` : ""}
              </div>
            </div>
          </div>
          <button class="btn-primary" data-action="refresh">↻ Actualiser</button>
        </div>

        <div class="tabs">
          <button class="tab-btn ${this._tab === "overview" ? "active" : ""}" data-tab="overview">🩺 Vue d'ensemble & Audit</button>
          <button class="tab-btn ${this._tab === "devices" ? "active" : ""}" data-tab="devices">🧩 Appareils Matter (${d ? d.nodes.length : 0})</button>
          <button class="tab-btn ${this._tab === "topology" ? "active" : ""}" data-tab="topology">🕸️ Topologie Réseau</button>
          <button class="tab-btn ${this._tab === "routers" ? "active" : ""}" data-tab="routers">📡 Routeurs & Thread (${d ? (d.border_routers || []).length : 0})</button>
        </div>

        ${body}
      </div>

      ${this._renderModal()}
      ${this._toast ? `<div class="toast ${this._toast.isError ? "err" : ""}">${this._esc(this._toast.msg)}</div>` : ""}
    `;

    this._bindEvents();
  }

  _bindEvents() {
    const root = this.shadowRoot;
    root.querySelectorAll("[data-tab]").forEach((el) => {
      el.addEventListener("click", () => {
        this._tab = el.dataset.tab;
        this._render();
      });
    });
    root.querySelectorAll("[data-goto-tab]").forEach((el) => {
      el.addEventListener("click", () => {
        this._tab = el.dataset.gotoTab;
        this._render();
      });
    });
    root.querySelectorAll("[data-filter]").forEach((el) => {
      el.addEventListener("click", () => {
        this._filter = el.dataset.filter;
        this._render();
      });
    });
    root.querySelectorAll("[data-action]").forEach((el) => {
      el.addEventListener("click", (ev) => {
        ev.stopPropagation();
        this._handleAction(el.dataset.action, el.dataset.node, {
          endpoint: el.dataset.ep,
          attempts: el.dataset.attempts,
          fabricIndex: el.dataset.fidx,
          softwareVersion: el.dataset.ver,
        });
      });
    });
    root.querySelectorAll("[data-open-modal]").forEach((el) => {
      el.addEventListener("click", (ev) => {
        ev.stopPropagation();
        this._openModal(el.dataset.openModal, el.dataset.modalTab || "entities");
      });
    });
    root.querySelectorAll("[data-toggle-node]").forEach((el) => {
      const evt = el.tagName === "INPUT" ? "change" : "click";
      el.addEventListener(evt, (ev) => {
        ev.stopPropagation();
        const nid = Number(el.dataset.toggleNode);
        const node = ((this._data && this._data.nodes) || []).find((x) => x.node_id === nid);
        this._toggleNode(node);
      });
    });
    root.querySelectorAll("[data-entity-slider]").forEach((el) => {
      el.addEventListener("change", () => {
        const val = Number(el.value);
        if (el.dataset.sliderKind === "brightness") {
          this._callEntityAction(el.dataset.entitySlider, "turn_on", { brightness_pct: val });
        }
      });
    });
    root.querySelectorAll("[data-temp-step]").forEach((el) => {
      el.addEventListener("click", () => {
        const next = Number(el.dataset.curTemp) + Number(el.dataset.tempStep);
        this._callEntityAction(el.dataset.entityId, "set_temperature", { temperature: next });
      });
    });

    // Search, Area, Label, Sort
    const search = root.getElementById("searchInput");
    if (search) {
      search.addEventListener("input", (e) => {
        this._search = e.target.value;
        this._render();
        const fresh = this.shadowRoot.getElementById("searchInput");
        if (fresh) {
          fresh.focus();
          fresh.setSelectionRange(fresh.value.length, fresh.value.length);
        }
      });
    }
    const areaSel = root.getElementById("areaSelect");
    if (areaSel) areaSel.addEventListener("change", (e) => { this._areaFilter = e.target.value; this._render(); });
    const labelSel = root.getElementById("labelSelect");
    if (labelSel) labelSel.addEventListener("change", (e) => { this._labelFilter = e.target.value; this._render(); });
    const sortSel = root.getElementById("sortSelect");
    if (sortSel) sortSel.addEventListener("change", (e) => { this._sortBy = e.target.value; this._render(); });

    // Topology events
    root.querySelectorAll("[data-topo-tr]").forEach((el) => {
      el.addEventListener("click", () => { this._topoTransport = el.dataset.topoTr; this._render(); });
    });
    const topoArea = root.getElementById("topoAreaSelect");
    if (topoArea) topoArea.addEventListener("change", (e) => { this._topoArea = e.target.value; this._render(); });
    root.querySelectorAll("[data-zoom]").forEach((el) => {
      el.addEventListener("click", () => {
        const z = el.dataset.zoom;
        this._topoZoom = z === "reset" ? 1.0 : Math.max(0.6, Math.min(1.6, this._topoZoom + Number(z)));
        this._render();
      });
    });
    const tgImg = root.getElementById("tgImg");
    if (tgImg) tgImg.addEventListener("change", (e) => { this._topoShowImages = e.target.checked; this._render(); });
    const tgMeta = root.getElementById("tgMeta");
    if (tgMeta) tgMeta.addEventListener("change", (e) => { this._topoShowMeta = e.target.checked; this._render(); });
    const tgEnt = root.getElementById("tgEnt");
    if (tgEnt) tgEnt.addEventListener("change", (e) => { this._topoShowEntities = e.target.checked; this._render(); });
    const tgSw = root.getElementById("tgSw");
    if (tgSw) tgSw.addEventListener("change", (e) => { this._topoShowSwitch = e.target.checked; this._render(); });

    root.querySelectorAll("[data-topo-toggle]").forEach((el) => {
      el.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const nid = Number(el.dataset.topoToggle);
        const node = ((this._data && this._data.nodes) || []).find((x) => x.node_id === nid);
        this._toggleNode(node);
      });
    });
    root.querySelectorAll("[data-topo-ota]").forEach((el) => {
      el.addEventListener("click", (ev) => {
        ev.stopPropagation();
        const nid = Number(el.dataset.topoOta);
        this._handleAction("install_ota", nid, { softwareVersion: el.dataset.ver });
      });
    });
    root.querySelectorAll("[data-topo-open]").forEach((el) => {
      el.addEventListener("click", () => {
        this._openModal(el.dataset.topoOpen, "entities");
      });
    });

    // Modal events
    const backdrop = root.getElementById("modalBackdrop");
    if (backdrop) {
      backdrop.addEventListener("click", (ev) => {
        if (ev.target === backdrop) this._closeModal();
      });
    }
    const closeBtn = root.getElementById("closeModalBtn");
    if (closeBtn) closeBtn.addEventListener("click", () => this._closeModal());
    root.querySelectorAll("[data-mtab]").forEach((el) => {
      el.addEventListener("click", () => { this._modalTab = el.dataset.mtab; this._render(); });
    });
    root.querySelectorAll("[data-ent-toggle]").forEach((el) => {
      el.addEventListener("change", () => this._callEntityAction(el.dataset.entToggle, "toggle"));
    });
    root.querySelectorAll("[data-ent-svc]").forEach((el) => {
      el.addEventListener("click", () => this._callEntityAction(el.dataset.entId, el.dataset.entSvc));
    });

    const saveImgBtn = root.getElementById("saveImgBtn");
    if (saveImgBtn) {
      saveImgBtn.addEventListener("click", async () => {
        const key = root.getElementById("imgScopeSelect").value;
        const fileInput = root.getElementById("imgFileInput");
        let url = root.getElementById("imgUrlInput").value.trim();
        if (fileInput && fileInput.files && fileInput.files[0]) {
          url = await this._resizeImageFile(fileInput.files[0]);
        }
        await this._saveProductImage(key, url);
      });
    }
    const resetImgBtn = root.getElementById("resetImgBtn");
    if (resetImgBtn) {
      resetImgBtn.addEventListener("click", async () => {
        const key = root.getElementById("imgScopeSelect").value;
        await this._saveProductImage(key, "");
      });
    }
  }
}

if (!customElements.get("domolink-matter-panel")) {
  customElements.define("domolink-matter-panel", DomoLinkMatterPanel);
}
