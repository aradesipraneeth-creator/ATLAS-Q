(function () {
  "use strict";

  const state = {
    lang: localStorage.getItem("atlasq_lang") || "en",
    token: localStorage.getItem("atlasq_token") || "",
    user: null,
    nowcast: null,
    flood: null,
    map: null,
    layerGroup: null,
    tourIndex: 0
  };

  const $ = (id) => document.getElementById(id);

  function t(key) {
    const dict = window.ATLASQ_I18N[state.lang] || window.ATLASQ_I18N.en;
    return dict[key] || window.ATLASQ_I18N.en[key] || key;
  }

  function applyLanguage(lang) {
    state.lang = window.ATLASQ_I18N[lang] ? lang : "en";
    localStorage.setItem("atlasq_lang", state.lang);
    document.querySelectorAll("[data-i18n]").forEach((el) => {
      el.textContent = t(el.getAttribute("data-i18n"));
    });
    document.querySelectorAll(".lang-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.getAttribute("data-lang") === state.lang);
    });
    if (!$("tourModal").classList.contains("hidden")) {
      renderTourStep();
    }
  }

  function playBuzzer() {
    try {
      const ctx = new (window.AudioContext || window.webkitAudioContext)();
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "triangle";
      osc.frequency.setValueAtTime(760, ctx.currentTime);
      osc.frequency.setValueAtTime(540, ctx.currentTime + 0.16);
      gain.gain.setValueAtTime(0.18, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + 0.4);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start();
      osc.stop(ctx.currentTime + 0.42);
    } catch (_) {}
  }

  function speakAlert() {
    if (!("speechSynthesis" in window)) return;
    const sum = state.nowcast ? state.nowcast.summary : null;
    const depth = state.flood ? state.flood.max_depth_m : 0.4;
    const langTag = state.lang === "te" ? "te-IN" : state.lang === "hi" ? "hi-IN" : "en-IN";
    const text = sum
      ? (state.lang === "te"
          ? `కాకినాడ తుఫాను అవకాశం ${sum.peak_storm_probability_pct} శాతం. గరిష్ట వరద లోతు ${depth} మీటర్లు.`
          : state.lang === "hi"
          ? `काकीनाडा तूफ़ान संभावना ${sum.peak_storm_probability_pct} प्रतिशत. अधिकतम बाढ़ गहराई ${depth} मीटर.`
          : `Kakinada peak storm probability is ${sum.peak_storm_probability_pct} percent, lightning risk ${sum.overall_lightning_risk}, max flood depth ${depth} meters.`)
      : "ATLAS-Q Kakinada monitoring is active.";
    window.speechSynthesis.cancel();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = langTag;
    window.speechSynthesis.speak(u);
  }

  async function apiFetch(url, opts = {}) {
    const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
    if (state.token) headers["Authorization"] = `Bearer ${state.token}`;
    const res = await fetch(url, Object.assign({}, opts, { headers }));
    return res;
  }

  function updateAuthUI() {
    if (state.user && state.token) {
      $("authLoggedOut").classList.add("hidden");
      $("authLoggedIn").classList.remove("hidden");
      $("sessionUser").textContent = `${state.user.display_name} (${state.user.username})`;
      $("sessionRole").textContent = state.user.role;
    } else {
      $("authLoggedOut").classList.remove("hidden");
      $("authLoggedIn").classList.add("hidden");
    }
  }

  function initMap() {
    if (state.map || typeof L === "undefined") return;
    state.map = L.map("r1Map").setView([16.9891, 82.2475], 11);
    L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "© OpenStreetMap"
    }).addTo(state.map);
    state.layerGroup = L.layerGroup().addTo(state.map);
  }

  function renderCellDetail(c) {
    $("cdId").textContent = c.cell_id;
    $("cdCape").textContent = `${c.cape_j_kg} J/kg`;
    $("cdRh").textContent = `${c.humidity_pct}%`;
    $("cdShear").textContent = `${c.wind_shear_ms} m/s`;
    $("cdProb").textContent = `${c.storm_probability_pct}%`;
    $("cdRisk").innerHTML = `<span class="badge badge-${c.lightning_risk}">${c.lightning_risk}</span>`;
  }

  async function loadR1(force = false) {
    const res = await apiFetch(force ? "/api/r1/refresh" : "/api/r1/nowcast", {
      method: force ? "POST" : "GET"
    });
    if (!res.ok) return;
    const data = await res.json();
    state.nowcast = data;
    $("kpiPeakProb").textContent = `${data.summary.peak_storm_probability_pct}%`;
    $("kpiRisk").innerHTML = `<span class="badge badge-${data.summary.overall_lightning_risk}">${data.summary.overall_lightning_risk}</span>`;
    $("r1Source").textContent = data.source.toUpperCase();
    $("r1Latency").textContent = `${data.model_latency_ms} ms`;
    $("r1Engine").textContent = data.model_engine;

    initMap();
    if (state.layerGroup && data.cells) {
      state.layerGroup.clearLayers();
      data.cells.forEach((c) => {
        const col = c.lightning_risk === "HIGH" ? "#dc3545" : c.lightning_risk === "MODERATE" ? "#f05a28" : "#16a34a";
        const marker = L.circleMarker([c.lat, c.lon], {
          radius: 13,
          color: col,
          fillColor: col,
          fillOpacity: 0.55,
          weight: 2
        }).addTo(state.layerGroup);
        marker.bindTooltip(`${c.cell_id}: ${c.storm_probability_pct}%`);
        marker.on("click", () => renderCellDetail(c));
      });
      if (data.cells.length > 0) renderCellDetail(data.cells[0]);
    }
  }

  async function loadSkill() {
    const res = await apiFetch("/api/r1/skill");
    if (!res.ok) return;
    const data = await res.json();
    const m = data.metrics;
    $("skPod").textContent = m.pod;
    $("skFar").textContent = m.far;
    $("skCsi").textContent = m.csi;
    const cm = m.confusion_matrix;
    $("skMatrix").textContent = `TP:${cm.tp} FP:${cm.fp} FN:${cm.fn} TN:${cm.tn} (n=${m.val_samples})`;
  }

  async function runR2(rainMm) {
    const res = await apiFetch("/api/r2/simulate", {
      method: "POST",
      body: JSON.stringify({ rain_mm: Number(rainMm) })
    });
    if (!res.ok) return;
    const data = await res.json();
    state.flood = data;
    $("kpiMaxDepth").textContent = `${data.max_depth_m} m`;
    $("kpiIou").textContent = data.iou_vs_past_event;
    $("r2Runtime").textContent = `${data.runtime_ms} ms`;

    const hm = $("floodHeatmap");
    hm.innerHTML = "";
    const flat = data.preview_grid_8x8.flat();
    const gmax = Math.max(0.25, ...flat);
    flat.forEach((v) => {
      const cell = document.createElement("div");
      cell.className = "hm-cell";
      const frac = Math.min(1, v / gmax);
      cell.style.background = frac > 0.65 ? "#f05a28" : `rgba(59, 130, 246, ${0.12 + frac * 0.72})`;
      if (frac > 0.65) cell.style.color = "#fff";
      cell.textContent = v.toFixed(1);
      hm.appendChild(cell);
    });

    const g = data.comparison.classical_greedy;
    const q = data.comparison.qubo_sa;
    $("r2CompareBody").innerHTML = `
      <tr><td>${q.method}</td><td><strong>${q.max_depth_m} m</strong></td><td>${q.flooded_area_km2}</td><td>${q.energy_cost_kwh}</td><td>${q.iou_vs_past_event}</td></tr>
      <tr><td>${g.method}</td><td>${g.max_depth_m} m</td><td>${g.flooded_area_km2}</td><td>${g.energy_cost_kwh}</td><td>${g.iou_vs_past_event}</td></tr>
    `;
    $("r2Reduction").textContent = `QUBO/SA peak depth reduction vs greedy: ${data.depth_reduction_vs_greedy_pct}% · CPU runtime: ${data.runtime_seconds}s`;
  }

  async function loadR3() {
    const res = await apiFetch("/api/r3/scenarios");
    if (!res.ok) return;
    const data = await res.json();
    $("r3WardsBody").innerHTML = data.wards.map((w) => {
      const cell = (mm) => {
        const s = w.scenarios[String(mm)];
        return `${s.depth_m}m <span class="badge badge-${s.risk_tier}">${s.risk_tier}</span>`;
      };
      return `<tr><td><strong>${w.ward_id}</strong> ${w.name}</td><td>${w.population.toLocaleString()}</td><td>${cell(50)}</td><td>${cell(100)}</td><td>${cell(150)}</td></tr>`;
    }).join("");
  }

  function exportFile(type) {
    if (!state.token) {
      $("dispatchResult").textContent = "Please sign in first to export bulletins.";
      return;
    }
    const mm = $("rainNumber").value || 100;
    window.open(`/api/r3/export/${type}?rain_mm=${encodeURIComponent(mm)}&token=${encodeURIComponent(state.token)}`, "_blank");
  }

  function renderTourStep() {
    const steps = (window.ATLASQ_I18N[state.lang] || window.ATLASQ_I18N.en).tourSteps;
    const step = steps[state.tourIndex] || steps[0];
    $("tourStepBadge").textContent = `${state.tourIndex + 1} / ${steps.length}`;
    $("tourTitle").textContent = step[0];
    $("tourBody").textContent = step[1];
  }

  function wireEvents() {
    document.querySelectorAll(".lang-btn").forEach((btn) => {
      btn.addEventListener("click", () => applyLanguage(btn.getAttribute("data-lang")));
    });
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const tab = btn.getAttribute("data-tab");
        document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b === btn));
        document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("active", p.id === `panel-${tab}`));
        if (tab === "r1" && state.map) setTimeout(() => state.map.invalidateSize(), 150);
      });
    });

    $("btnVoiceAlert").addEventListener("click", speakAlert);
    $("btnBuzzer").addEventListener("click", playBuzzer);
    $("btnTour").addEventListener("click", () => {
      state.tourIndex = 0;
      renderTourStep();
      $("tourModal").classList.remove("hidden");
    });
    $("tourSkip").addEventListener("click", () => {
      $("tourModal").classList.add("hidden");
      localStorage.setItem("atlasq_tour_done", "1");
    });
    $("tourNext").addEventListener("click", () => {
      const steps = (window.ATLASQ_I18N[state.lang] || window.ATLASQ_I18N.en).tourSteps;
      if (state.tourIndex < steps.length - 1) {
        state.tourIndex += 1;
        renderTourStep();
      } else {
        $("tourModal").classList.add("hidden");
        localStorage.setItem("atlasq_tour_done", "1");
      }
    });

    $("loginForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      $("authMsg").textContent = "";
      const res = await apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ username: $("loginUser").value.trim(), password: $("loginPass").value })
      });
      const body = await res.json();
      if (!res.ok) {
        $("authMsg").textContent = body.detail || "Login failed";
        return;
      }
      state.token = body.access_token;
      state.user = body.user;
      localStorage.setItem("atlasq_token", state.token);
      updateAuthUI();
    });

    $("btnLogout").addEventListener("click", () => {
      state.token = "";
      state.user = null;
      localStorage.removeItem("atlasq_token");
      updateAuthUI();
    });

    $("btnRefreshR1").addEventListener("click", () => loadR1(true));
    $("rainRange").addEventListener("input", () => { $("rainNumber").value = $("rainRange").value; });
    $("rainNumber").addEventListener("input", () => { $("rainRange").value = $("rainNumber").value; });
    $("btnSimulate").addEventListener("click", () => runR2($("rainNumber").value));
    $("btnExportGeojson").addEventListener("click", () => exportFile("geojson"));
    $("btnExportPdf").addEventListener("click", () => exportFile("pdf"));

    $("dispatchForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const res = await apiFetch("/api/r3/dispatch", {
        method: "POST",
        body: JSON.stringify({
          ward_id: $("dispatchWard").value,
          rain_mm: Number($("dispatchRain").value),
          message: $("dispatchMsg").value,
          language: state.lang
        })
      });
      const body = await res.json();
      $("dispatchResult").textContent = res.ok
        ? `✔ ${body.receipt_id} (${body.mode}) — ${body.ward.name} [${body.ward.risk_tier}]`
        : `✖ HTTP ${res.status}: ${body.detail || "Denied"}`;
      if (res.ok) playBuzzer();
    });

    $("subForm").addEventListener("submit", async (e) => {
      e.preventDefault();
      const res = await apiFetch("/api/r3/subscriptions", {
        method: "POST",
        body: JSON.stringify({
          ward_id: $("subWard").value,
          channel: $("subChannel").value,
          language: state.lang,
          threshold_mm: Number($("subThreshold").value),
          active: true
        })
      });
      const body = await res.json();
      $("subResult").textContent = res.ok ? `✔ Saved: ${body.ward_id} / ${body.channel}` : `✖ HTTP ${res.status}: ${body.detail || "Error"}`;
    });

    $("btnLoadAudit").addEventListener("click", async () => {
      const res = await apiFetch("/api/r4/audit?limit=40");
      const body = await res.json();
      if (!res.ok) {
        $("auditMsg").textContent = `✖ HTTP ${res.status}: ${body.detail || "Admin only"}`;
        $("auditBody").innerHTML = "";
        return;
      }
      $("auditMsg").textContent = `Loaded ${body.entries.length} entries.`;
      $("auditBody").innerHTML = body.entries.map((row) =>
        `<tr><td>${row.ts_utc.slice(11, 19)}</td><td>${row.actor}</td><td>${row.action}</td><td>${row.status_code}</td><td>${row.detail}</td></tr>`
      ).join("");
    });
  }

  async function boot() {
    applyLanguage(state.lang);
    wireEvents();
    if (state.token) {
      const res = await apiFetch("/api/auth/me");
      if (res.ok) {
        const u = await res.json();
        state.user = u;
      } else {
        state.token = "";
        localStorage.removeItem("atlasq_token");
      }
    }
    updateAuthUI();
    await Promise.all([loadR1(false), loadSkill(), runR2(100), loadR3()]);
    if (!localStorage.getItem("atlasq_tour_done")) {
      state.tourIndex = 0;
      renderTourStep();
      $("tourModal").classList.remove("hidden");
    }
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
