/* Minimal Classroom UI Controller for Traffic Flow Simulator (Phase 3.1).
 * Delegates all simulation physics strictly to the Python Flask backend while
 * enforcing race-free sequential stepping, revision checks, and immediate slider usability.
 */

(function () {
  "use strict";

  const API = window.TrafficAPI;
  const Renderer = window.TrafficRenderer;

  let currentState = null;
  let currentRevision = 0;
  let ringHitTargets = [];
  let spaceTimeMode = "speed";
  let playbackFps = 6;
  let isPlaying = false;
  let isStepInFlight = false;
  let playTimerId = null;
  let activeAbortController = null;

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

  function updatePlayButton() {
    const btn = document.getElementById("btn-toggle-play");
    const stepBtn = document.getElementById("btn-step-one");
    const step = currentState && currentState.snapshot ? currentState.snapshot.step : 0;

    if (isPlaying) {
      btn.textContent = "Pause";
    } else {
      btn.textContent = step > 0 ? "Resume" : "Start";
    }
    stepBtn.disabled = isPlaying;
  }

  function syncControlsFromConfig(cfg) {
    const densityPct = Math.round(cfg.density * 100);
    const brakingPct = Math.round(cfg.slowdown_prob * 100);
    const slowPct = Math.round(cfg.slow_fraction * 100);

    document.getElementById("slider-density").value = String(densityPct);
    document.getElementById("label-density").textContent = `${densityPct}%`;

    document.getElementById("slider-braking").value = String(brakingPct);
    document.getElementById("label-braking").textContent = `${brakingPct}%`;

    document.getElementById("slider-slow").value = String(slowPct);
    document.getElementById("label-slow").textContent = `${slowPct}%`;

    // Sync Advanced Settings fields
    document.getElementById("adv-road-length").value = cfg.road_length;
    document.getElementById("adv-fast-vmax").value = cfg.fast_max_speed;
    document.getElementById("adv-slow-vmax").value = cfg.slow_max_speed;
    document.getElementById("adv-layout").value = cfg.initial_layout;
    document.getElementById("adv-speed-mode").value = cfg.initial_speed_mode;
    document.getElementById("adv-seed").value =
      cfg.seed_str !== null && cfg.seed_str !== undefined ? cfg.seed_str : "";
  }

  function highlightPreset(presetId) {
    document.querySelectorAll(".preset-chip").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.presetId === presetId);
    });
    const moreSelect = document.getElementById("adv-more-presets");
    const extraIds = ["moderate_traffic", "deterministic", "stop_and_go_waves", "complete_gridlock"];
    moreSelect.value = extraIds.includes(presetId) ? presetId : "";
  }

  function renderReadouts(state) {
    const snap = state.snapshot;
    const inst = state.instantaneous;
    const avg = state.averaged;
    const ref = state.analytical_reference;

    // 4 Essential Live Measurements (plain-English physical units; N/A when undefined)
    document.getElementById("kpi-vehicles").textContent = String(snap.num_vehicles);
    document.getElementById("kpi-speed").textContent =
      inst.mean_speed_kmh === null ? "N/A" : `${fmt(inst.mean_speed_kmh, 1)} km/h`;
    document.getElementById("kpi-flow").textContent =
      inst.flow_veh_per_hour === null
        ? "N/A"
        : `${Math.round(inst.flow_veh_per_hour).toLocaleString()} veh/h`;
    document.getElementById("kpi-stopped").textContent =
      inst.stopped_percent === null ? "N/A" : `${fmt(inst.stopped_percent, 1)}%`;

    // Secondary Detailed Metrics (inside collapsible Historical Graphs & Detailed Metrics)
    document.getElementById("d-step").textContent = String(snap.step);
    document.getElementById("d-rho").textContent = `${fmt(snap.actual_density, 4)} veh/cell`;
    document.getElementById("d-classes").textContent =
      `${snap.num_fast_vehicles} fast / ${snap.num_slow_vehicles} slow`;
    document.getElementById("d-slow-share").textContent =
      snap.actual_slow_fraction === null
        ? "N/A"
        : `${(snap.actual_slow_fraction * 100).toFixed(1)}%`;
    document.getElementById("d-inst-speed").textContent =
      inst.mean_speed === null ? "N/A" : `${fmt(inst.mean_speed, 3)} cells/step`;
    document.getElementById("d-inst-flow").textContent =
      inst.flow === null ? "N/A (at t=0)" : `${fmt(inst.flow, 4)} veh/step`;

    document.getElementById("d-avg-steps").textContent = String(avg.steps_averaged);
    document.getElementById("d-avg-speed").textContent =
      avg.mean_speed === null
        ? "N/A"
        : `${fmt(avg.mean_speed, 3)} cells/step (${fmt(avg.mean_speed_kmh, 1)} km/h)`;
    document.getElementById("d-avg-flow").textContent =
      avg.mean_flow === null
        ? "N/A"
        : `${fmt(avg.mean_flow, 4)} veh/step (${Math.round(avg.mean_flow_veh_per_hour).toLocaleString()} veh/h)`;
    document.getElementById("d-avg-stopped").textContent =
      avg.mean_stopped_percent === null
        ? "N/A"
        : `${fmt(avg.mean_stopped_vehicles, 2)} (${fmt(avg.mean_stopped_percent, 1)}%)`;
    document.getElementById("d-avg-class-speed").textContent =
      `${fmt(avg.fast_mean_speed, 2)} / ${fmt(avg.slow_mean_speed, 2)} cells/step`;

    if (ref.applicable) {
      const tag =
        ref.formula === "deterministic_exact_eq6"
          ? `Exact J = ${fmt(ref.reference_flow, 4)} veh/step`
          : `Approx. upper bound J ≈ ${fmt(ref.reference_flow, 4)} veh/step (not exact)`;
      document.getElementById("d-analytical").textContent = tag;
    } else {
      document.getElementById("d-analytical").textContent = `N/A (${ref.reason})`;
    }
  }

  function renderCanvases() {
    if (!currentState) return;
    if (!document.getElementById("page-simulation").classList.contains("is-active")) return;

    ringHitTargets = Renderer.renderCircularRing(
      document.getElementById("canvas-ring"),
      currentState
    );

    if (document.getElementById("details-spacetime").open) {
      Renderer.renderSpaceTimeDiagram(
        document.getElementById("canvas-spacetime"),
        currentState,
        spaceTimeMode
      );
    }

    if (document.getElementById("details-history").open) {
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
        color: "#dc2626",
        formatTick: (v) => `${Math.round(v)}%`,
      });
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
    updatePlayButton();
  }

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
    updatePlayButton();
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
      const delayMs = Math.max(40, Math.round(1000 / playbackFps));
      playTimerId = setTimeout(() => executeStep(true), delayMs);
    }
  }

  function startPlayback() {
    if (isPlaying) return;
    showError("");
    isPlaying = true;
    updatePlayButton();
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

    return {
      road_length: roadLength,
      density: Number(document.getElementById("slider-density").value) / 100.0,
      slowdown_prob: Number(document.getElementById("slider-braking").value) / 100.0,
      slow_fraction: Number(document.getElementById("slider-slow").value) / 100.0,
      max_speed: fastVmax,
      slow_max_speed: slowVmax,
      initial_layout: document.getElementById("adv-layout").value,
      initial_speed_mode: document.getElementById("adv-speed-mode").value,
      seed: seedStr === "" ? null : seedStr,
    };
  }

  async function reinitialize(payload, resumeIfRunning) {
    const wasRunning = isPlaying;
    stopPlayback();
    showError("");
    try {
      const state = await API.initSimulation(payload);
      applyState(state, true);
      if (resumeIfRunning && wasRunning) {
        startPlayback();
      }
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
        }
      });
    });

    // About Model modal dialog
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

  function setupHoverInspector() {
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
        const kmh = (closest.speed * 27).toFixed(0);
        const maxKmh = (closest.maxSpeed * 27).toFixed(0);
        inspector.textContent =
          `${closest.vehicleClass} #${closest.index + 1} · Cell ${closest.cell} · ` +
          `Speed ${kmh} / ${maxKmh} km/h (${closest.speed}/${closest.maxSpeed} cells/step) · ` +
          `Gap ahead: ${closest.gap} cells`;
      } else {
        inspector.textContent =
          "Hover over any vehicle on the ring to inspect its speed, class, and headway gap.";
      }
    });
  }

  function bindPrimarySlider(sliderId, labelId) {
    const slider = document.getElementById(sliderId);
    const label = document.getElementById(labelId);
    slider.addEventListener("input", () => {
      label.textContent = `${slider.value}%`;
    });
    slider.addEventListener("change", () => {
      try {
        const payload = readPayloadFromControls();
        reinitialize(payload, true);
      } catch (err) {
        showError(err.message);
      }
    });
  }

  async function bootstrap() {
    setupNavigation();
    setupHoverInspector();
    window.TrafficAnalysis.init();

    // Start/Pause toggle and Reset
    document.getElementById("btn-toggle-play").addEventListener("click", () => {
      if (isPlaying) stopPlayback();
      else startPlayback();
    });
    document.getElementById("btn-reset").addEventListener("click", resetSimulation);

    // 3 primary presets
    document.querySelectorAll(".preset-chip").forEach((btn) => {
      btn.addEventListener("click", () => {
        reinitialize({ preset_id: btn.dataset.presetId }, false);
      });
    });

    // Extra presets inside Advanced Settings
    document.getElementById("adv-more-presets").addEventListener("change", (evt) => {
      const id = evt.target.value;
      if (id) {
        reinitialize({ preset_id: id }, false);
      }
    });

    // 3 primary sliders (density, random braking, slow vehicles)
    bindPrimarySlider("slider-density", "label-density");
    bindPrimarySlider("slider-braking", "label-braking");
    bindPrimarySlider("slider-slow", "label-slow");

    // Advanced Settings form & single step
    document.getElementById("sim-advanced-form").addEventListener("submit", (evt) => {
      evt.preventDefault();
      try {
        reinitialize(readPayloadFromControls(), false);
      } catch (err) {
        showError(err.message);
      }
    });
    document.getElementById("btn-step-one").addEventListener("click", () => {
      if (!isPlaying) executeStep(false);
    });

    // Display playback speed slider (never resets the simulation)
    const fpsSlider = document.getElementById("input-playback-fps");
    const fpsLabel = document.getElementById("val-playback-fps");
    fpsSlider.addEventListener("input", () => {
      playbackFps = Number(fpsSlider.value);
      fpsLabel.textContent = `${playbackFps} steps/s`;
    });

    // Secondary disclosures redraw immediately when expanded
    document.getElementById("details-spacetime").addEventListener("toggle", () => {
      renderCanvases();
    });
    document.getElementById("details-history").addEventListener("toggle", () => {
      renderCanvases();
    });

    // Space-time color toggle
    document.querySelectorAll("[data-st-mode]").forEach((btn) => {
      btn.addEventListener("click", () => {
        spaceTimeMode = btn.dataset.stMode;
        document.querySelectorAll("[data-st-mode]").forEach((b) => {
          b.classList.toggle("is-active", b === btn);
        });
        renderCanvases();
      });
    });

    window.addEventListener("resize", () => renderCanvases());

    // Fetch initial state from Python backend
    try {
      const state = await API.getSimState();
      applyState(state, true);
    } catch (err) {
      showError(`Unable to connect to local Python server: ${err.message}`);
    }
  }

  document.addEventListener("DOMContentLoaded", bootstrap);
})();
