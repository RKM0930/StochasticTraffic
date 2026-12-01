/* Main application controller for the StochasticTraffic Scientific Laboratory.
 * Coordinates navigation, live simulation controls, race-free sequential stepping,
 * preset loading, parameter validation, and Canvas redraws.
 */

(function () {
  "use strict";

  const API = window.TrafficAPI;
  const Renderer = window.TrafficRenderer;

  let currentState = null;
  let currentRevision = 0;
  let presetsById = {};
  let ringHitTargets = [];
  let spaceTimeMode = "speed";
  let playbackFps = 6;
  let isPlaying = false;
  let isStepInFlight = false;
  let playTimerId = null;
  let activeAbortController = null;
  let hasUnappliedChanges = false;

  function fmt(val, digits) {
    if (val === null || val === undefined || !Number.isFinite(val)) {
      return "N/A";
    }
    return Number(val).toFixed(digits);
  }

  function fmtPct(val, digits) {
    if (val === null || val === undefined || !Number.isFinite(val)) {
      return "N/A";
    }
    return `${Number(val).toFixed(digits)}%`;
  }

  function setSimStatus(label, cssClass) {
    const pill = document.getElementById("sim-status-badge");
    pill.textContent = label;
    pill.className = `status-pill ${cssClass}`;
  }

  function showSimError(msg) {
    const banner = document.getElementById("sim-error-banner");
    if (!msg) {
      banner.textContent = "";
      banner.classList.add("is-hidden");
    } else {
      banner.textContent = msg;
      banner.classList.remove("is-hidden");
    }
  }

  function setPendingChanges(flag) {
    hasUnappliedChanges = flag;
    document.getElementById("pending-badge").classList.toggle("is-hidden", !flag);
  }

  function syncFormFromConfig(cfg) {
    document.getElementById("input-road-length").value = cfg.road_length;
    document.getElementById("input-density").value = Number(cfg.density.toFixed(4));
    document.getElementById("input-max-speed").value = cfg.fast_max_speed;
    document.getElementById("input-slow-max-speed").value = cfg.slow_max_speed;
    document.getElementById("input-slow-fraction").value = Math.round(cfg.slow_fraction * 100);
    document.getElementById("input-slowdown-prob").value = Number(cfg.slowdown_prob.toFixed(4));
    document.getElementById("input-layout").value = cfg.initial_layout;
    document.getElementById("input-speed-mode").value = cfg.initial_speed_mode;
    document.getElementById("input-seed").value = cfg.seed_str !== null && cfg.seed_str !== undefined ? cfg.seed_str : "";
    setPendingChanges(false);
  }

  function highlightActivePreset(presetId) {
    document.querySelectorAll(".preset-btn").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.presetId === presetId);
    });
    const descEl = document.getElementById("preset-description");
    if (presetId && presetsById[presetId]) {
      const p = presetsById[presetId];
      descEl.textContent = `${p.summary} ${p.phenomenon_note}`;
    } else {
      descEl.textContent = "Custom parameter configuration active.";
    }
  }

  function updatePlaybackButtons() {
    const btnStart = document.getElementById("btn-start");
    const btnPause = document.getElementById("btn-pause");
    const btnStep = document.getElementById("btn-step");
    const stepCount = currentState && currentState.snapshot ? currentState.snapshot.step : 0;

    btnStart.disabled = isPlaying;
    btnStart.textContent = !isPlaying && stepCount > 0 ? "Resume" : "Start";
    btnPause.disabled = !isPlaying;
    btnStep.disabled = isPlaying;
  }

  function renderMetrics(state) {
    const snap = state.snapshot;
    const inst = state.instantaneous;
    const avg = state.averaged;
    const cfg = state.config;
    const ref = state.analytical_reference;

    // Conserved composition
    document.getElementById("m-step").textContent = String(snap.step);
    document.getElementById("m-total-n").textContent = `${snap.num_vehicles} / ${snap.road_length}`;
    document.getElementById("m-actual-rho").textContent = `${fmt(snap.actual_density, 4)} veh/cell`;
    document.getElementById("m-class-counts").textContent =
      `${snap.num_fast_vehicles} fast / ${snap.num_slow_vehicles} slow`;
    document.getElementById("m-actual-slow").textContent =
      snap.actual_slow_fraction === null ? "N/A" : `${(snap.actual_slow_fraction * 100).toFixed(1)}%`;

    // Instantaneous step metrics
    document.getElementById("m-inst-speed").textContent =
      inst.mean_speed === null
        ? "N/A"
        : `${fmt(inst.mean_speed, 3)} cells/step (${fmt(inst.mean_speed_kmh, 1)} km/h)`;
    document.getElementById("m-inst-flow").textContent =
      inst.flow === null
        ? "N/A (at t=0)"
        : `${fmt(inst.flow, 4)} veh/step (${fmt(inst.flow_veh_per_hour, 0)} veh/h)`;
    document.getElementById("m-inst-stopped").textContent = String(inst.stopped_vehicles);
    document.getElementById("m-inst-stopped-pct").textContent = fmtPct(inst.stopped_percent, 1);
    document.getElementById("m-inst-class-speed").textContent =
      `${fmt(inst.fast_mean_speed, 2)} / ${fmt(inst.slow_mean_speed, 2)}`;

    // Cumulative session averages
    document.getElementById("m-avg-steps").textContent = String(avg.steps_averaged);
    document.getElementById("m-avg-speed").textContent =
      avg.mean_speed === null
        ? "N/A"
        : `${fmt(avg.mean_speed, 3)} cells/step (${fmt(avg.mean_speed_kmh, 1)} km/h)`;
    document.getElementById("m-avg-flow").textContent =
      avg.mean_flow === null
        ? "N/A"
        : `${fmt(avg.mean_flow, 4)} veh/step (${fmt(avg.mean_flow_veh_per_hour, 0)} veh/h)`;
    document.getElementById("m-avg-stopped").textContent = fmt(avg.mean_stopped_vehicles, 2);
    document.getElementById("m-avg-stopped-pct").textContent = fmtPct(avg.mean_stopped_percent, 1);
    document.getElementById("m-avg-class-speed").textContent =
      `${fmt(avg.fast_mean_speed, 2)} / ${fmt(avg.slow_mean_speed, 2)}`;

    // Ring caption & analytical reference strip
    document.getElementById("ring-caption").textContent =
      `L = ${cfg.road_length} cells (${(cfg.road_length * 7.5).toFixed(0)} m) · v_max = ${cfg.fast_max_speed}` +
      (cfg.num_slow_vehicles > 0 ? ` / ${cfg.slow_max_speed}` : "") +
      ` · p = ${cfg.slowdown_prob.toFixed(2)}`;

    const noteEl = document.getElementById("live-analytical-note");
    if (ref.applicable) {
      const label =
        ref.formula === "deterministic_exact_eq6"
          ? "Exact Homogeneous Deterministic Reference (Eq. 6)"
          : "Dilute Free-Flow Approximate Upper Bound (Eq. 7 — not exact)";
      noteEl.innerHTML =
        `<strong>${label}:</strong> ` +
        `J = <span class="mono-val">${fmt(ref.reference_flow, 4)} veh/step</span>, ` +
        `&rho;<sub>c</sub> = <span class="mono-val">${fmt(ref.critical_density, 4)}</span>. ${ref.reason}`;
    } else {
      noteEl.innerHTML = `<strong>Analytical Reference:</strong> N/A &mdash; ${ref.reason}`;
    }
  }

  function renderAllCanvases() {
    if (!currentState) return;
    const liveSection = document.getElementById("section-live");
    if (!liveSection.classList.contains("is-active")) return;

    ringHitTargets = Renderer.renderCircularRing(
      document.getElementById("canvas-ring"),
      currentState
    );
    Renderer.renderSpaceTimeDiagram(
      document.getElementById("canvas-spacetime"),
      currentState,
      spaceTimeMode
    );

    const maxSpeed = Math.max(1, currentState.config.fast_max_speed);
    const history = currentState.history || [];

    Renderer.renderLineChart(document.getElementById("chart-speed"), history, "mean_speed", {
      yMin: 0,
      yMax: maxSpeed,
      color: "#0284c7",
      formatTick: (v) => v.toFixed(1),
    });

    Renderer.renderLineChart(document.getElementById("chart-flow"), history, "flow", {
      yMin: 0,
      yMax: 1.0,
      color: "#1d4ed8",
      formatTick: (v) => v.toFixed(2),
    });

    Renderer.renderLineChart(document.getElementById("chart-stopped"), history, "stopped_percent", {
      yMin: 0,
      yMax: 100,
      color: "#c81e1e",
      formatTick: (v) => `${Math.round(v)}%`,
    });
  }

  function applyState(state, syncForm) {
    currentState = state;
    currentRevision = state.revision;
    if (syncForm) {
      syncFormFromConfig(state.config);
    }
    highlightActivePreset(state.preset_id);
    renderMetrics(state);
    renderAllCanvases();
    updatePlaybackButtons();
  }

  function stopPlayback(newStatusLabel, newStatusClass) {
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
    if (newStatusLabel) {
      setSimStatus(newStatusLabel, newStatusClass);
    }
    updatePlaybackButtons();
  }

  async function executeSingleStep(isFromLoop) {
    if (isStepInFlight || !currentState) return;
    isStepInFlight = true;
    const expectedRev = currentRevision;
    const controller = new AbortController();
    activeAbortController = controller;

    try {
      const state = await API.stepSimulation(1, expectedRev, controller.signal);
      // Drop stale responses if a reset/reinit happened while in flight.
      if (state.revision !== currentRevision) {
        return;
      }
      applyState(state, false);
      showSimError("");
    } catch (err) {
      if (err.name === "AbortError") {
        return;
      }
      if (err.code === "stale_revision") {
        return;
      }
      stopPlayback("Error", "status-error");
      showSimError(err.message);
      return;
    } finally {
      isStepInFlight = false;
      if (activeAbortController === controller) {
        activeAbortController = null;
      }
    }

    if (isFromLoop && isPlaying) {
      const delayMs = Math.max(40, Math.round(1000 / playbackFps));
      playTimerId = setTimeout(() => executeSingleStep(true), delayMs);
    }
  }

  function startPlayback() {
    if (isPlaying) return;
    showSimError("");
    isPlaying = true;
    setSimStatus("Running", "status-running");
    updatePlaybackButtons();
    executeSingleStep(true);
  }

  function pausePlayback() {
    if (!isPlaying) return;
    stopPlayback("Paused", "status-paused");
  }

  function readAndValidateForm() {
    const roadLength = Number(document.getElementById("input-road-length").value);
    const density = Number(document.getElementById("input-density").value);
    const maxSpeed = Number(document.getElementById("input-max-speed").value);
    const slowMaxSpeed = Number(document.getElementById("input-slow-max-speed").value);
    const slowPct = Number(document.getElementById("input-slow-fraction").value);
    const slowdownProb = Number(document.getElementById("input-slowdown-prob").value);
    const seedStr = document.getElementById("input-seed").value.trim();

    if (!Number.isInteger(roadLength) || roadLength < 1 || roadLength > 500) {
      throw new Error("Road length must be an integer between 1 and 500 cells.");
    }
    if (!Number.isFinite(density) || density < 0 || density > 1) {
      throw new Error("Target density must be between 0.0 and 1.0.");
    }
    if (!Number.isInteger(maxSpeed) || maxSpeed < 1 || maxSpeed > 15) {
      throw new Error("Fast maximum speed must be an integer between 1 and 15 cells/step.");
    }
    if (!Number.isInteger(slowMaxSpeed) || slowMaxSpeed < 1 || slowMaxSpeed > maxSpeed) {
      throw new Error(`Slow maximum speed must be an integer between 1 and ${maxSpeed}.`);
    }
    if (!Number.isFinite(slowPct) || slowPct < 0 || slowPct > 100) {
      throw new Error("Slow vehicle proportion must be between 0% and 100%.");
    }
    if (!Number.isFinite(slowdownProb) || slowdownProb < 0 || slowdownProb > 1) {
      throw new Error("Slowdown probability p must be between 0.0 and 1.0.");
    }
    if (seedStr !== "" && !/^\d+$/.test(seedStr)) {
      throw new Error("Random seed must be a non-negative integer (digits only) or left blank.");
    }

    return {
      road_length: roadLength,
      density,
      max_speed: maxSpeed,
      slow_max_speed: slowMaxSpeed,
      slow_fraction: slowPct / 100.0,
      slowdown_prob: slowdownProb,
      initial_layout: document.getElementById("input-layout").value,
      initial_speed_mode: document.getElementById("input-speed-mode").value,
      seed: seedStr === "" ? null : seedStr,
    };
  }

  async function applyParameters(payload) {
    stopPlayback("Loading", "status-loading");
    showSimError("");
    try {
      const state = await API.initSimulation(payload);
      applyState(state, true);
      setSimStatus("Ready", "status-ready");
    } catch (err) {
      setSimStatus("Error", "status-error");
      showSimError(err.message);
    }
  }

  async function resetSimulation() {
    stopPlayback("Loading", "status-loading");
    showSimError("");
    try {
      const state = await API.resetSimulation();
      applyState(state, true);
      setSimStatus("Ready", "status-ready");
    } catch (err) {
      setSimStatus("Error", "status-error");
      showSimError(err.message);
    }
  }

  function setupNavigation() {
    document.querySelectorAll(".nav-tab").forEach((tab) => {
      tab.addEventListener("click", () => {
        const target = tab.dataset.tab;
        document.querySelectorAll(".nav-tab").forEach((t) => t.classList.toggle("is-active", t === tab));
        document.querySelectorAll(".tab-panel").forEach((panel) => {
          panel.classList.toggle("is-active", panel.id === `section-${target}`);
        });
        if (target === "live") {
          renderAllCanvases();
        }
      });
    });
  }

  function setupRingHover() {
    const canvas = document.getElementById("canvas-ring");
    const inspector = document.getElementById("vehicle-inspector");

    canvas.addEventListener("mousemove", (evt) => {
      if (!ringHitTargets.length) return;
      const rect = canvas.getBoundingClientRect();
      const mx = evt.clientX - rect.left;
      const my = evt.clientY - rect.top;

      let closest = null;
      let minDist = Infinity;
      for (let i = 0; i < ringHitTargets.length; i++) {
        const t = ringHitTargets[i];
        const d = Math.hypot(mx - t.x, my - t.y);
        if (d <= t.hitRadius && d < minDist) {
          minDist = d;
          closest = t;
        }
      }

      if (closest) {
        inspector.textContent =
          `Vehicle #${closest.index} · Class: ${closest.vehicleClass} · ` +
          `Cell: ${closest.cell} · Speed: ${closest.speed} / ${closest.maxSpeed} cells/step · ` +
          `Gap ahead: ${closest.gap} empty cells`;
      } else {
        inspector.textContent =
          "Hover over a vehicle on the ring to inspect its exact Python state (class, cell, speed, gap).";
      }
    });
  }

  async function bootstrap() {
    setupNavigation();
    setupRingHover();
    window.TrafficExperiments.init();

    // Playback buttons
    document.getElementById("btn-start").addEventListener("click", startPlayback);
    document.getElementById("btn-pause").addEventListener("click", pausePlayback);
    document.getElementById("btn-step").addEventListener("click", () => {
      if (!isPlaying) {
        setSimStatus("Paused", "status-paused");
        executeSingleStep(false);
      }
    });
    document.getElementById("btn-reset").addEventListener("click", resetSimulation);

    // Display playback speed slider (strictly display cadence, never resets simulation)
    const fpsInput = document.getElementById("input-playback-fps");
    const fpsVal = document.getElementById("val-playback-fps");
    fpsInput.addEventListener("input", () => {
      playbackFps = Number(fpsInput.value);
      fpsVal.textContent = `${playbackFps} steps/s`;
    });

    // Space-time color toggle
    document.querySelectorAll("[data-st-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        spaceTimeMode = btn.dataset.stMode;
        document.querySelectorAll("[data-st-mode]").forEach((b) => {
          b.classList.toggle("is-active", b === btn);
        });
        renderAllCanvases();
      });
    });

    // Track unapplied parameter edits
    const form = document.getElementById("sim-config-form");
    form.querySelectorAll("input, select").forEach((el) => {
      el.addEventListener("input", () => setPendingChanges(true));
      el.addEventListener("change", () => setPendingChanges(true));
    });

    form.addEventListener("submit", (evt) => {
      evt.preventDefault();
      try {
        const payload = readAndValidateForm();
        applyParameters(payload);
      } catch (err) {
        showSimError(err.message);
      }
    });

    window.addEventListener("resize", () => renderAllCanvases());

    // Load presets and initial simulation state from Python backend
    setSimStatus("Loading", "status-loading");
    try {
      const [presetData, simState] = await Promise.all([
        API.getPresets(),
        API.getSimState(),
      ]);

      const container = document.getElementById("preset-buttons");
      container.innerHTML = "";
      (presetData.presets || []).forEach((preset) => {
        presetsById[preset.id] = preset;
        const btn = document.createElement("button");
        btn.type = "button";
        btn.className = "preset-btn";
        btn.dataset.presetId = preset.id;
        btn.textContent = preset.name;
        btn.title = preset.summary;
        btn.addEventListener("click", () => {
          if (preset.recommended_playback_fps) {
            playbackFps = preset.recommended_playback_fps;
            fpsInput.value = String(playbackFps);
            fpsVal.textContent = `${playbackFps} steps/s`;
          }
          applyParameters({ preset_id: preset.id });
        });
        container.appendChild(btn);
      });

      applyState(simState, true);
      setSimStatus("Ready", "status-ready");
    } catch (err) {
      setSimStatus("Error", "status-error");
      showSimError(`Failed to initialize from local Flask backend: ${err.message}`);
    }
  }

  document.addEventListener("DOMContentLoaded", bootstrap);
})();
