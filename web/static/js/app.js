/* Simplified Simulation Controller, Theme Toggle, and Navigation.
 * Delegates all traffic simulation mathematics strictly to the Python backend.
 */

(function () {
  "use strict";

  const API = window.TrafficAPI;
  const Renderer = window.TrafficRenderer;

  const PLAYBACK_FPS = 6;

  let currentState = null;
  let currentRevision = 0;
  let spaceTimeMode = "speed";
  let isPlaying = false;
  let isStepInFlight = false;
  let playTimerId = null;
  let activeAbortController = null;
  let hasPendingEdits = false;

  function fmt(val, digits) {
    if (val === null || val === undefined || !Number.isFinite(val)) return "N/A";
    return Number(val).toFixed(digits);
  }

  function showError(msg) {
    const el = document.getElementById("sim-error");
    if (!msg) {
      el.textContent = "";
      el.classList.add("is-hidden");
    } else {
      el.textContent = msg;
      el.classList.remove("is-hidden");
    }
  }

  /* ==================== Theme Manager ==================== */
  function readStoredTheme() {
    try {
      const val = window.localStorage.getItem("st-theme");
      return val === "light" || val === "dark" ? val : null;
    } catch (_) {
      return null;
    }
  }

  function writeStoredTheme(theme) {
    try {
      window.localStorage.setItem("st-theme", theme);
    } catch (_) {
      // Ignore storage failures when localStorage is unavailable or blocked.
    }
  }

  function updateThemeButton(theme) {
    const btn = document.getElementById("btn-toggle-theme");
    if (!btn) return;
    const isDark = theme === "dark";
    btn.setAttribute("aria-label", isDark ? "Switch to light mode" : "Switch to dark mode");
    btn.setAttribute("aria-pressed", isDark ? "true" : "false");
    btn.title = isDark ? "Switch to light mode" : "Switch to dark mode";
  }

  function applyTheme(theme, persist) {
    const resolved = theme === "dark" ? "dark" : "light";
    document.documentElement.dataset.theme = resolved;
    if (persist) {
      writeStoredTheme(resolved);
    }
    updateThemeButton(resolved);
    // Redraw all visible canvases with updated palette without touching simulation state.
    renderCanvases();
    if (window.TrafficResearch && typeof window.TrafficResearch.redraw === "function") {
      window.TrafficResearch.redraw();
    }
  }

  function setupTheme() {
    const initial = document.documentElement.dataset.theme === "dark" ? "dark" : "light";
    updateThemeButton(initial);

    const btn = document.getElementById("btn-toggle-theme");
    if (btn) {
      btn.addEventListener("click", () => {
        const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
        applyTheme(next, true);
      });
    }

    if (window.matchMedia) {
      const media = window.matchMedia("(prefers-color-scheme: dark)");
      const handleOsChange = (evt) => {
        if (readStoredTheme() === null) {
          applyTheme(evt.matches ? "dark" : "light", false);
        }
      };
      if (typeof media.addEventListener === "function") {
        media.addEventListener("change", handleOsChange);
      } else if (typeof media.addListener === "function") {
        media.addListener(handleOsChange);
      }
    }
  }

  /* ==================== Pending Parameter Guard ==================== */
  function setPendingEdits(pending) {
    hasPendingEdits = Boolean(pending);
    document.getElementById("pending-reset-banner").classList.toggle("is-hidden", !hasPendingEdits);
    document.getElementById("reinit-note").classList.toggle("is-hidden", hasPendingEdits);
  }

  function updateSliderLabels() {
    const dPct = Number(document.getElementById("slider-density").value);
    const bPct = Number(document.getElementById("slider-braking").value);
    const sPct = Number(document.getElementById("slider-slow").value);

    document.getElementById("label-density").textContent = `${dPct}% (\u03C1 = ${(dPct / 100).toFixed(2)})`;
    document.getElementById("label-braking").textContent = `${bPct}% (p = ${(bPct / 100).toFixed(2)})`;
    document.getElementById("label-slow").textContent = `${sPct}%`;
  }

  function syncControlsFromConfig(cfg) {
    document.getElementById("slider-density").value = String(Math.round(cfg.density * 100));
    document.getElementById("slider-braking").value = String(Math.round(cfg.slowdown_prob * 100));
    document.getElementById("slider-slow").value = String(Math.round(cfg.slow_fraction * 100));
    updateSliderLabels();

    document.getElementById("adv-road-length").value = cfg.road_length;
    document.getElementById("adv-fast-vmax").value = cfg.fast_max_speed;
    document.getElementById("adv-slow-vmax").value = cfg.slow_max_speed;
    document.getElementById("adv-seed").value =
      cfg.seed_str !== null && cfg.seed_str !== undefined ? cfg.seed_str : "";

    setPendingEdits(false);
  }

  function highlightPreset(presetId) {
    document.querySelectorAll(".preset-chip").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.presetId === presetId);
    });
  }

  function updatePlayButtons() {
    const playBtn = document.getElementById("btn-toggle-play");
    const stepBtn = document.getElementById("btn-step-one");
    const step = currentState && currentState.snapshot ? currentState.snapshot.step : 0;

    if (isPlaying) {
      playBtn.textContent = "Pause";
    } else {
      playBtn.textContent = step > 0 ? "Resume" : "Start";
    }
    stepBtn.disabled = isPlaying;
  }

  /* ==================== Live Readouts ==================== */
  function renderReadouts(state) {
    const snap = state.snapshot;
    const inst = state.instantaneous;
    const avg = state.averaged;
    const step = snap.step;

    const contextEl = document.getElementById("metrics-step-context");
    contextEl.textContent =
      step === 0
        ? "Step 0 \u00B7 Initial state (step or start to measure flow)"
        : `Step ${step} \u00B7 Current step & ${avg.steps_averaged}-step session avg`;

    // 1. Number of Vehicles
    document.getElementById("kpi-vehicles").textContent = String(snap.num_vehicles);
    const vehSub =
      snap.num_slow_vehicles > 0
        ? `\u03C1 = ${fmt(snap.actual_density, 2)} \u00B7 ${snap.num_slow_vehicles} slow, ${snap.num_fast_vehicles} fast`
        : `\u03C1 = ${fmt(snap.actual_density, 2)} (${snap.road_length} cells)`;
    document.getElementById("kpi-vehicles-sub").textContent = vehSub;

    // 2. Average Speed (km/h)
    document.getElementById("kpi-speed").textContent =
      inst.mean_speed_kmh === null ? "N/A" : `${fmt(inst.mean_speed_kmh, 1)} km/h`;
    document.getElementById("kpi-speed-avg").textContent =
      avg.mean_speed_kmh === null ? "Avg: N/A" : `Avg: ${fmt(avg.mean_speed_kmh, 1)} km/h`;

    // 3. Traffic Flow (veh/h)
    document.getElementById("kpi-flow").textContent =
      inst.flow_veh_per_hour === null
        ? "N/A"
        : `${Math.round(inst.flow_veh_per_hour).toLocaleString()} veh/h`;
    document.getElementById("kpi-flow-avg").textContent =
      avg.mean_flow_veh_per_hour === null
        ? "Avg: N/A"
        : `Avg: ${Math.round(avg.mean_flow_veh_per_hour).toLocaleString()} veh/h`;

    // 4. Stopped Vehicles (%)
    document.getElementById("kpi-stopped").textContent =
      inst.stopped_percent === null ? "N/A" : `${fmt(inst.stopped_percent, 1)}%`;
    document.getElementById("kpi-stopped-avg").textContent =
      avg.mean_stopped_percent === null ? "Avg: N/A" : `Avg: ${fmt(avg.mean_stopped_percent, 1)}%`;
  }

  function renderSpaceTimeLegend() {
    const el = document.getElementById("spacetime-legend");
    if (!el) return;
    if (spaceTimeMode === "class") {
      el.innerHTML =
        '<span class="legend-item"><span class="swatch swatch-class-fast"></span>Fast vehicle class</span>' +
        '<span class="legend-item"><span class="swatch swatch-class-slow"></span>Slow vehicle class</span>';
    } else {
      el.innerHTML =
        '<span class="legend-item"><span class="swatch swatch-stop"></span>Stopped (v = 0)</span>' +
        '<span class="legend-item"><span class="swatch swatch-low"></span>Slow (v = 1&ndash;2)</span>' +
        '<span class="legend-item"><span class="swatch swatch-mid"></span>Medium (v = 3&ndash;4)</span>' +
        '<span class="legend-item"><span class="swatch swatch-high"></span>Fast (v &ge; 5)</span>';
    }
  }

  function renderCanvases() {
    if (!currentState) return;
    if (!document.getElementById("page-simulation").classList.contains("is-active")) return;

    Renderer.renderCircularRing(document.getElementById("canvas-ring"), currentState);

    if (document.getElementById("details-spacetime").open) {
      Renderer.renderSpaceTimeDiagram(
        document.getElementById("canvas-spacetime"),
        currentState,
        spaceTimeMode
      );
    }
  }

  function applyState(state, syncInputs) {
    currentState = state;
    currentRevision = state.revision;
    if (syncInputs) {
      syncControlsFromConfig(state.config);
    }
    highlightPreset(state.preset_id);
    renderReadouts(state);
    renderCanvases();
    updatePlayButtons();
  }

  /* ==================== Playback & Stepping ==================== */
  function stopPlayback() {
    isPlaying = false;
    if (playTimerId !== null) {
      clearTimeout(playTimerId);
      playTimerId = null;
    }
    if (activeAbortController) {
      activeAbortController.abort();
      activeAbortController = null;
    }
    isStepInFlight = false;
    updatePlayButtons();
  }

  async function executeStep(loop) {
    if (isStepInFlight || !currentState) return;
    isStepInFlight = true;
    const expectedRev = currentRevision;
    const controller = new AbortController();
    activeAbortController = controller;

    try {
      const state = await API.stepSimulation(1, expectedRev, controller.signal);
      if (state.revision !== currentRevision) return;
      applyState(state, false);
      showError("");
    } catch (err) {
      if (err.name === "AbortError" || err.code === "stale_revision") return;
      stopPlayback();
      showError(err.message);
      return;
    } finally {
      isStepInFlight = false;
      if (activeAbortController === controller) {
        activeAbortController = null;
      }
    }

    if (loop && isPlaying) {
      const delayMs = Math.round(1000 / PLAYBACK_FPS);
      playTimerId = setTimeout(() => executeStep(true), delayMs);
    }
  }

  function startPlayback() {
    if (isPlaying) return;
    showError("");
    isPlaying = true;
    updatePlayButtons();
    executeStep(true);
  }

  function readPayloadFromControls() {
    const roadLength = Number(document.getElementById("adv-road-length").value);
    const fastVmax = Number(document.getElementById("adv-fast-vmax").value);
    const slowVmax = Number(document.getElementById("adv-slow-vmax").value);
    const seedStr = document.getElementById("adv-seed").value.trim();

    if (!Number.isInteger(roadLength) || roadLength < 1 || roadLength > 500) {
      throw new Error("Road length must be an integer between 1 and 500.");
    }
    if (!Number.isInteger(fastVmax) || fastVmax < 1 || fastVmax > 15) {
      throw new Error("Fast max speed must be an integer between 1 and 15.");
    }
    if (!Number.isInteger(slowVmax) || slowVmax < 1 || slowVmax > fastVmax) {
      throw new Error(`Slow max speed must be an integer between 1 and ${fastVmax}.`);
    }
    if (seedStr !== "" && !/^\d+$/.test(seedStr)) {
      throw new Error("Random seed must contain digits only (or be left blank).");
    }

    const layout =
      currentState && currentState.config ? currentState.config.initial_layout : "random";
    const speedMode =
      currentState && currentState.config ? currentState.config.initial_speed_mode : "zero";

    return {
      road_length: roadLength,
      density: Number(document.getElementById("slider-density").value) / 100.0,
      slowdown_prob: Number(document.getElementById("slider-braking").value) / 100.0,
      slow_fraction: Number(document.getElementById("slider-slow").value) / 100.0,
      max_speed: fastVmax,
      slow_max_speed: slowVmax,
      initial_layout: layout,
      initial_speed_mode: speedMode,
      seed: seedStr === "" ? null : seedStr,
    };
  }

  async function reinitialize(payload) {
    stopPlayback();
    showError("");
    try {
      const state = await API.initSimulation(payload);
      applyState(state, true);
    } catch (err) {
      showError(err.message);
    }
  }

  async function resetSimulation() {
    stopPlayback();
    showError("");
    try {
      const state = await API.resetSimulation();
      applyState(state, true);
    } catch (err) {
      showError(err.message);
    }
  }

  /* ==================== Navigation & Modal ==================== */
  function setupNavigation() {
    document.querySelectorAll(".nav-link").forEach((btn) => {
      btn.addEventListener("click", () => {
        const target = btn.dataset.page;
        document.querySelectorAll(".nav-link").forEach((b) => b.classList.toggle("is-active", b === btn));
        document.querySelectorAll(".page-section").forEach((sec) => {
          sec.classList.toggle("is-active", sec.id === `page-${target}`);
        });
        if (target === "simulation") {
          renderCanvases();
        } else if (target === "research" && window.TrafficResearch) {
          window.TrafficResearch.onShow();
        }
      });
    });

    const dialog = document.getElementById("about-dialog");
    document.getElementById("btn-open-about").addEventListener("click", () => {
      if (typeof dialog.showModal === "function") dialog.showModal();
      else dialog.setAttribute("open", "");
    });
    document.getElementById("btn-close-about").addEventListener("click", () => {
      if (typeof dialog.close === "function") dialog.close();
      else dialog.removeAttribute("open");
    });
    dialog.addEventListener("click", (evt) => {
      if (evt.target === dialog && typeof dialog.close === "function") {
        dialog.close();
      }
    });
  }

  function bindPrimarySlider(sliderId) {
    const slider = document.getElementById(sliderId);
    slider.addEventListener("input", () => {
      updateSliderLabels();
      if (currentState && currentState.snapshot && currentState.snapshot.step > 0) {
        setPendingEdits(true);
      }
    });
    slider.addEventListener("change", () => {
      updateSliderLabels();
      if (!currentState || currentState.snapshot.step === 0) {
        try {
          reinitialize(readPayloadFromControls());
        } catch (err) {
          showError(err.message);
        }
      } else {
        setPendingEdits(true);
      }
    });
  }

  /* ==================== Bootstrap ==================== */
  async function bootstrap() {
    setupTheme();
    setupNavigation();
    renderSpaceTimeLegend();

    if (window.TrafficResearch && typeof window.TrafficResearch.init === "function") {
      window.TrafficResearch.init();
    }

    document.getElementById("btn-toggle-play").addEventListener("click", () => {
      if (isPlaying) stopPlayback();
      else startPlayback();
    });
    document.getElementById("btn-step-one").addEventListener("click", () => {
      if (!isPlaying) executeStep(false);
    });
    document.getElementById("btn-reset").addEventListener("click", resetSimulation);

    // 3 primary presets
    document.querySelectorAll(".preset-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        reinitialize({ preset_id: btn.dataset.presetId });
      });
    });

    // 3 primary sliders
    bindPrimarySlider("slider-density");
    bindPrimarySlider("slider-braking");
    bindPrimarySlider("slider-slow");

    // Pending parameter confirmation buttons
    document.getElementById("btn-apply-pending").addEventListener("click", () => {
      try {
        reinitialize(readPayloadFromControls());
      } catch (err) {
        showError(err.message);
      }
    });
    document.getElementById("btn-discard-pending").addEventListener("click", () => {
      if (currentState) {
        syncControlsFromConfig(currentState.config);
      }
      showError("");
    });

    // Collapsed Advanced Settings form
    document.getElementById("sim-advanced-form").addEventListener("submit", (evt) => {
      evt.preventDefault();
      try {
        reinitialize(readPayloadFromControls());
      } catch (err) {
        showError(err.message);
      }
    });

    // Space-time diagram toggle and color mode
    document.getElementById("details-spacetime").addEventListener("toggle", () => {
      renderCanvases();
    });
    document.querySelectorAll("[data-st-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        spaceTimeMode = btn.dataset.stMode;
        document.querySelectorAll("[data-st-mode]").forEach((b) => {
          b.classList.toggle("is-active", b === btn);
        });
        renderSpaceTimeLegend();
        renderCanvases();
      });
    });

    window.addEventListener("resize", () => {
      renderCanvases();
      if (window.TrafficResearch && typeof window.TrafficResearch.redraw === "function") {
        window.TrafficResearch.redraw();
      }
    });

    try {
      const state = await API.getSimState();
      applyState(state, true);
    } catch (err) {
      showError(`Unable to connect to local Python server: ${err.message}`);
    }
  }

  document.addEventListener("DOMContentLoaded", bootstrap);
})();
