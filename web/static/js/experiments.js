/* Simplified Analysis Page Controller (Phase 3.1).
 * Provides one-click access to:
 *   1. Density vs. Traffic Flow (Fundamental Diagram)
 *   2. Slow Vehicles vs. Traffic Flow (Slow Vehicle Impact)
 *   3. Mathematical Verification (Deterministic p = 0 vs. Eq. 6)
 * Advanced settings retain full control over repetitions, warm-up, measurement
 * steps, seeds, and optional Parameter Sensitivity sweeps (Exp C).
 */

window.TrafficAnalysis = (function () {
  "use strict";

  const API = window.TrafficAPI;

  const DESCRIPTIONS = {
    fundamental_diagram:
      "Measures how traffic flow and speed change from an empty road to full gridlock across different levels of random braking.",
    slow_vehicle_impact:
      "Shows how adding slower vehicles (0% to 100%) affects traffic flow and average speed on a single-lane road without overtaking.",
    verification:
      "Compares deterministic simulation results (no random braking) against the exact mathematical solution J(ρ) = min(ρ v_max, 1 − ρ).",
    parameter_sensitivity:
      "Varies one parameter at a time (random braking, maximum speed, or road length) while holding all other settings fixed.",
  };

  const RESULT_HEADINGS = {
    fundamental_diagram: "Density vs. Traffic Flow",
    slow_vehicle_impact: "Slow Vehicles vs. Traffic Flow",
    verification: "Mathematical Verification",
    parameter_sensitivity: "Parameter Sensitivity Analysis",
  };

  const PLOT_TITLES = {
    flow_density: "Traffic Flow vs. Density",
    speed_density: "Average Speed vs. Density",
    slow_flow: "Slow Vehicles vs. Traffic Flow",
    slow_speed: "Slow Vehicles vs. Average Speed",
    sensitivity_flow: "Parameter vs. Traffic Flow",
    sensitivity_speed: "Parameter vs. Average Speed",
    verification_comparison: "Simulated vs. Exact Mathematical Flow",
  };

  const SWEEP_DEFAULTS = {
    slowdown_prob: "0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6",
    max_speed: "1, 2, 3, 4, 5, 6, 7",
    road_length: "50, 100, 150, 200, 300, 500",
  };

  let selectedMode = "fundamental_diagram";
  let sensitivityOverride = false;
  let activeJobId = null;
  let pollTimer = null;

  function effectiveMode() {
    return sensitivityOverride ? "parameter_sensitivity" : selectedMode;
  }

  function fmt(val, digits) {
    if (val === null || val === undefined || !Number.isFinite(val)) return "N/A";
    return Number(val).toFixed(digits);
  }

  function fmtSci(val) {
    if (val === null || val === undefined || !Number.isFinite(val)) return "N/A";
    return Number(val).toExponential(2);
  }

  function fmtPct(val, digits) {
    if (val === null || val === undefined || !Number.isFinite(val)) return "N/A";
    return `${(Number(val) * 100).toFixed(digits)}%`;
  }

  function showError(msg) {
    const el = document.getElementById("analysis-error");
    if (!msg) {
      el.textContent = "";
      el.classList.add("is-hidden");
    } else {
      el.textContent = msg;
      el.classList.remove("is-hidden");
    }
  }

  function syncModePanels() {
    const mode = effectiveMode();
    document.getElementById("analysis-summary").textContent = DESCRIPTIONS[mode] || "";

    document.querySelectorAll(".choice-btn").forEach((btn) => {
      btn.classList.toggle("is-active", !sensitivityOverride && btn.dataset.analysis === selectedMode);
    });

    document.querySelectorAll(".adv-subpanel").forEach((panel) => {
      panel.classList.toggle("is-hidden", panel.id !== `adv-panel-${mode}`);
    });

    const isVerif = mode === "verification";
    document.getElementById("wrap-exp-runs").classList.toggle("is-hidden", isVerif);
    document.getElementById("wrap-exp-seed").classList.toggle("is-hidden", isVerif);
  }

  function buildPayload() {
    const mode = effectiveMode();
    const warmup = document.getElementById("exp-warmup").value;
    const steps = document.getElementById("exp-steps").value;

    if (mode === "verification") {
      const roadLength = Number(document.getElementById("verif-L").value);
      const userWarmup = Number(warmup);
      // Ensure adequate deterministic steady-state warm-up (at least 2*L if using default).
      return {
        road_length: document.getElementById("verif-L").value,
        max_speed: document.getElementById("verif-vmax").value,
        warmup_steps: Math.max(userWarmup, 2 * roadLength),
        steps,
        initial_layout: document.getElementById("verif-layout").value,
        seed: document.getElementById("verif-seed").value.trim(),
      };
    }

    const base = {
      experiment_type: mode,
      warmup_steps: warmup,
      steps,
      num_runs: document.getElementById("exp-runs").value,
      seed: document.getElementById("exp-seed").value.trim(),
    };

    if (mode === "fundamental_diagram") {
      return {
        ...base,
        road_length: document.getElementById("expA-L").value,
        max_speed: document.getElementById("expA-vmax").value,
        slow_fraction: document.getElementById("expA-slow-frac").value,
        slow_max_speed: document.getElementById("expA-slow-vmax").value,
        slowdown_probs: document.getElementById("expA-probs").value,
        densities: document.getElementById("expA-densities").value,
      };
    }

    if (mode === "slow_vehicle_impact") {
      return {
        ...base,
        road_length: document.getElementById("expB-L").value,
        density: document.getElementById("expB-density").value,
        max_speed: document.getElementById("expB-vmax").value,
        slow_max_speed: document.getElementById("expB-slow-vmax").value,
        slowdown_prob: document.getElementById("expB-p").value,
        slow_fractions: document.getElementById("expB-fractions").value,
      };
    }

    return {
      ...base,
      sweep_parameter: document.getElementById("expC-param").value,
      sweep_values: document.getElementById("expC-values").value,
      road_length: document.getElementById("expC-L").value,
      density: document.getElementById("expC-density").value,
      max_speed: document.getElementById("expC-vmax").value,
      slowdown_prob: document.getElementById("expC-p").value,
      slow_fraction: 0.0,
    };
  }

  function setRunningState(running) {
    const runBtn = document.getElementById("btn-run-analysis");
    const cancelBtn = document.getElementById("btn-cancel-analysis");
    const progBox = document.getElementById("analysis-progress");

    runBtn.disabled = running;
    runBtn.textContent = running ? "Running…" : "Run Analysis";
    cancelBtn.classList.toggle("is-hidden", !running || effectiveMode() === "verification");
    progBox.classList.toggle("is-hidden", !running);
  }

  function renderCompletedJob(job) {
    const res = job.result;
    if (!res) return;

    document.getElementById("analysis-empty").classList.add("is-hidden");
    document.getElementById("analysis-results").classList.remove("is-hidden");

    const expType = res.experiment_type;
    const jobId = encodeURIComponent(job.job_id);
    document.getElementById("results-heading").textContent = RESULT_HEADINGS[expType] || "Results";
    document.getElementById("results-note").textContent =
      res.scientific_note ||
      (expType === "verification"
        ? `Deterministic check (L=${res.config.road_length}, v_max=${res.config.max_speed}, p=0).`
        : "");

    document.getElementById("link-export-csv").href = `/api/experiments/${jobId}/export.csv`;
    document.getElementById("link-export-json").href = `/api/experiments/${jobId}/export.json`;

    // Verification summary strip
    const verifStrip = document.getElementById("verif-summary");
    if (expType === "verification") {
      verifStrip.classList.remove("is-hidden");
      const badge = document.getElementById("verif-badge");
      badge.textContent = res.all_passed ? "VERIFIED PASS" : "MISMATCH";
      badge.classList.toggle("is-fail", !res.all_passed);
      document.getElementById("verif-rho-c").textContent = fmt(res.critical_density, 4);
      document.getElementById("verif-j-max").textContent = `${fmt(res.max_theoretical_flow, 4)} veh/step`;
      document.getElementById("verif-max-err").textContent = fmtSci(res.max_abs_flow_error);
    } else {
      verifStrip.classList.add("is-hidden");
    }

    // Plots
    const plotsEl = document.getElementById("results-plots");
    plotsEl.innerHTML = "";
    const plots = res.plots || [];
    plotsEl.classList.toggle("single-plot", plots.length === 1);
    const bust = Date.now();

    plots.forEach((plotName) => {
      const fig = document.createElement("div");
      fig.className = "plot-figure";
      const srcUrl = `/api/experiments/${jobId}/plot/${encodeURIComponent(plotName)}.png?v=${bust}`;
      const dlUrl = `/api/experiments/${jobId}/plot/${encodeURIComponent(plotName)}.png?download=1`;
      fig.innerHTML = `
        <div class="plot-figure-bar">
          <span>${PLOT_TITLES[plotName] || plotName}</span>
          <a class="btn btn-sm" href="${dlUrl}" download>Export PNG</a>
        </div>
        <img src="${srcUrl}" alt="${PLOT_TITLES[plotName] || plotName}">
      `;
      plotsEl.appendChild(fig);
    });

    // Results Table
    const thead = document.querySelector("#results-table thead");
    const tbody = document.querySelector("#results-table tbody");
    thead.innerHTML = "";
    tbody.innerHTML = "";

    let headers = [];
    if (expType === "verification") {
      document.getElementById("table-subtitle").textContent =
        "Flow in vehicles/step · Speed in cells/step · Tolerance 1.0e-10";
      headers = [
        "Target ρ", "Vehicles", "Actual ρ",
        "Simulated Flow", "Exact Flow", "|Error|",
        "Simulated Speed", "Exact Speed", "Result",
      ];
    } else if (expType === "fundamental_diagram") {
      document.getElementById("table-subtitle").textContent =
        `Mean ± SD & SEM across ${res.config.num_runs} independent runs`;
      headers = [
        "Braking p", "Target ρ", "Vehicles", "Actual ρ",
        "Mean Flow (veh/step)", "SD", "SEM",
        "Mean Speed (cells/step)", "SD", "SEM",
      ];
    } else if (expType === "slow_vehicle_impact") {
      document.getElementById("table-subtitle").textContent =
        `Mean ± SD & SEM across ${res.config.num_runs} independent runs`;
      headers = [
        "Target Slow %", "Slow / Total", "Actual Slow %", "Actual ρ",
        "Mean Flow (veh/step)", "SD", "SEM",
        "Mean Speed (cells/step)", "SD", "SEM",
      ];
    } else {
      document.getElementById("table-subtitle").textContent =
        `Mean ± SD & SEM across ${res.config.num_runs} independent runs`;
      headers = [
        res.config.sweep_parameter, "Vehicles", "Actual ρ",
        "Mean Flow (veh/step)", "SD", "SEM",
        "Mean Speed (cells/step)", "SD", "SEM",
      ];
    }

    const hr = document.createElement("tr");
    headers.forEach((h) => {
      const th = document.createElement("th");
      th.textContent = h;
      hr.appendChild(th);
    });
    thead.appendChild(hr);

    res.rows.forEach((row) => {
      const tr = document.createElement("tr");
      let cells = [];
      if (expType === "verification") {
        cells = [
          fmt(row.target_density, 4),
          String(row.num_vehicles),
          fmt(row.actual_density, 4),
          fmt(row.simulated_flow, 6),
          fmt(row.theoretical_flow, 6),
          fmtSci(row.abs_flow_error),
          fmt(row.simulated_mean_speed, 4),
          fmt(row.theoretical_mean_speed, 4),
          row.passed ? "PASS" : "FAIL",
        ];
      } else if (expType === "fundamental_diagram") {
        cells = [
          fmt(row.slowdown_prob, 2),
          fmt(row.target_density, 4),
          String(row.num_vehicles),
          fmt(row.actual_density, 4),
          fmt(row.mean_flow, 5),
          fmt(row.flow_std, 5),
          fmt(row.flow_sem, 5),
          fmt(row.mean_speed, 4),
          fmt(row.speed_std, 4),
          fmt(row.speed_sem, 4),
        ];
      } else if (expType === "slow_vehicle_impact") {
        cells = [
          fmtPct(row.target_slow_fraction, 1),
          `${row.num_slow_vehicles} / ${row.num_vehicles}`,
          fmtPct(row.actual_slow_fraction, 1),
          fmt(row.actual_density, 4),
          fmt(row.mean_flow, 5),
          fmt(row.flow_std, 5),
          fmt(row.flow_sem, 5),
          fmt(row.mean_speed, 4),
          fmt(row.speed_std, 4),
          fmt(row.speed_sem, 4),
        ];
      } else {
        cells = [
          String(row.parameter_value),
          String(row.num_vehicles),
          fmt(row.actual_density, 4),
          fmt(row.mean_flow, 5),
          fmt(row.flow_std, 5),
          fmt(row.flow_sem, 5),
          fmt(row.mean_speed, 4),
          fmt(row.speed_std, 4),
          fmt(row.speed_sem, 4),
        ];
      }

      cells.forEach((val, idx) => {
        const td = document.createElement("td");
        td.textContent = val;
        if (expType === "verification" && idx === cells.length - 1) {
          td.style.fontWeight = "700";
          td.style.color = row.passed ? "#15803d" : "#b91c1c";
        }
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });

    document.getElementById("results-config-json").textContent = JSON.stringify(res.config, null, 2);
  }

  function stopPolling() {
    if (pollTimer !== null) {
      clearTimeout(pollTimer);
      pollTimer = null;
    }
  }

  async function pollJob(jobId) {
    if (jobId !== activeJobId) return;
    try {
      const job = await API.getExperimentJob(jobId);
      if (jobId !== activeJobId) return;

      document.getElementById("analysis-progress-fill").style.width = `${job.progress_percent}%`;
      document.getElementById("analysis-progress-text").textContent =
        `${job.current_stage} (${job.completed_units}/${job.total_units})`;
      document.getElementById("analysis-elapsed").textContent =
        job.elapsed_seconds != null ? `${job.elapsed_seconds.toFixed(1)}s` : "";

      if (job.status === "queued" || job.status === "running") {
        pollTimer = setTimeout(() => pollJob(jobId), 180);
        return;
      }

      setRunningState(false);
      if (job.status === "completed") {
        renderCompletedJob(job);
      } else if (job.status === "cancelled") {
        showError("Analysis cancelled.");
      } else {
        showError(job.error || "Analysis failed.");
      }
    } catch (err) {
      setRunningState(false);
      showError(err.message);
    }
  }

  async function runAnalysis() {
    showError("");
    stopPolling();

    const mode = effectiveMode();
    const payload = buildPayload();
    setRunningState(true);
    document.getElementById("analysis-progress-fill").style.width = "10%";
    document.getElementById("analysis-progress-text").textContent = "Computing in Python engine…";
    document.getElementById("analysis-elapsed").textContent = "";

    try {
      if (mode === "verification") {
        const job = await API.runVerification(payload);
        activeJobId = job.job_id;
        setRunningState(false);
        renderCompletedJob(job);
      } else {
        const job = await API.startExperiment(payload);
        activeJobId = job.job_id;
        pollJob(job.job_id);
      }
    } catch (err) {
      setRunningState(false);
      showError(err.message);
    }
  }

  async function cancelAnalysis() {
    if (!activeJobId) return;
    document.getElementById("btn-cancel-analysis").disabled = true;
    try {
      await API.cancelExperimentJob(activeJobId);
    } catch (err) {
      showError(err.message);
    } finally {
      document.getElementById("btn-cancel-analysis").disabled = false;
    }
  }

  function init() {
    document.querySelectorAll(".choice-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        selectedMode = btn.dataset.analysis;
        sensitivityOverride = false;
        document.getElementById("chk-sensitivity-mode").checked = false;
        showError("");
        syncModePanels();
      });
    });

    document.getElementById("chk-sensitivity-mode").addEventListener("change", (e) => {
      sensitivityOverride = Boolean(e.target.checked);
      showError("");
      syncModePanels();
    });

    document.getElementById("expC-param").addEventListener("change", (e) => {
      document.getElementById("expC-values").value = SWEEP_DEFAULTS[e.target.value] || "";
    });

    document.getElementById("btn-run-analysis").addEventListener("click", runAnalysis);
    document.getElementById("btn-cancel-analysis").addEventListener("click", cancelAnalysis);

    syncModePanels();
  }

  return { init };
})();
