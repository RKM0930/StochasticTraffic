/* Experiment Lab (Experiments A, B, C) and Model Verification controllers.
 * All computation executes in Python via Flask; JS manages progress polling,
 * cancellation, table formatting, and PNG/CSV/JSON export links.
 */

window.TrafficExperiments = (function () {
  "use strict";

  const API = window.TrafficAPI;

  const SWEEP_DEFAULTS = {
    slowdown_prob: "0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6",
    max_speed: "1, 2, 3, 4, 5, 6, 7",
    road_length: "50, 100, 150, 200, 300, 500",
  };

  const PLOT_TITLES = {
    flow_density: "Flow vs. Density (Fundamental Diagram)",
    speed_density: "Mean Speed vs. Density",
    slow_flow: "Slow-Vehicle Proportion vs. Mean Flow",
    slow_speed: "Slow-Vehicle Proportion vs. Mean Speed",
    sensitivity_flow: "Parameter Sensitivity: Mean Flow",
    sensitivity_speed: "Parameter Sensitivity: Mean Speed",
  };

  let activeExpType = "fundamental_diagram";
  let currentJobId = null;
  let pollTimer = null;

  function fmt(val, digits) {
    if (val === null || val === undefined || !Number.isFinite(val)) {
      return "N/A";
    }
    return Number(val).toFixed(digits);
  }

  function fmtSci(val) {
    if (val === null || val === undefined || !Number.isFinite(val)) {
      return "N/A";
    }
    return Number(val).toExponential(2);
  }

  function fmtPct(val, digits) {
    if (val === null || val === undefined || !Number.isFinite(val)) {
      return "N/A";
    }
    return `${(Number(val) * 100).toFixed(digits)}%`;
  }

  function showError(bannerId, msg) {
    const el = document.getElementById(bannerId);
    if (!msg) {
      el.textContent = "";
      el.classList.add("is-hidden");
    } else {
      el.textContent = msg;
      el.classList.remove("is-hidden");
    }
  }

  function setExpStatus(statusText, cssClass) {
    const pill = document.getElementById("exp-status-pill");
    pill.textContent = statusText;
    pill.className = `status-pill ${cssClass}`;
  }

  function buildExperimentPayload() {
    const base = {
      experiment_type: activeExpType,
      warmup_steps: document.getElementById("exp-warmup").value,
      steps: document.getElementById("exp-steps").value,
      num_runs: document.getElementById("exp-runs").value,
      seed: document.getElementById("exp-seed").value.trim(),
    };

    if (activeExpType === "fundamental_diagram") {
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

    if (activeExpType === "slow_vehicle_impact") {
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
      slow_fraction: document.getElementById("expC-slow-frac").value,
      slow_max_speed: document.getElementById("expC-slow-vmax").value,
    };
  }

  function renderExperimentResults(job) {
    const res = job.result;
    if (!res) return;

    document.getElementById("exp-empty-state").classList.add("is-hidden");
    document.getElementById("exp-output").classList.remove("is-hidden");

    const jobId = encodeURIComponent(job.job_id);
    document.getElementById("link-exp-csv").href = `/api/experiments/${jobId}/export.csv`;
    document.getElementById("link-exp-json").href = `/api/experiments/${jobId}/export.json`;
    document.getElementById("exp-scientific-note").textContent = res.scientific_note || "";

    // Render Matplotlib PNG cards
    const plotsGrid = document.getElementById("exp-plots-grid");
    plotsGrid.innerHTML = "";
    const cacheBust = Date.now();
    (res.plots || []).forEach((plotName) => {
      const card = document.createElement("div");
      card.className = "plot-card";
      const plotUrl = `/api/experiments/${jobId}/plot/${encodeURIComponent(plotName)}.png?v=${cacheBust}`;
      const dlUrl = `/api/experiments/${jobId}/plot/${encodeURIComponent(plotName)}.png?download=1`;
      card.innerHTML = `
        <div class="plot-card-header">
          <span>${PLOT_TITLES[plotName] || plotName}</span>
          <a class="btn btn-sm" href="${dlUrl}" download>Export PNG</a>
        </div>
        <img class="plot-image" src="${plotUrl}" alt="${PLOT_TITLES[plotName] || plotName}">
      `;
      plotsGrid.appendChild(card);
    });

    // Render Numerical Results Table
    const thead = document.querySelector("#exp-table thead");
    const tbody = document.querySelector("#exp-table tbody");
    thead.innerHTML = "";
    tbody.innerHTML = "";

    let headers = [];
    if (res.experiment_type === "fundamental_diagram") {
      headers = [
        "p", "Target ρ", "N", "Actual ρ", "Actual Slow %",
        "Mean J (veh/step)", "SD J", "SEM J",
        "Mean v̄ (cells/step)", "SD v̄", "SEM v̄",
      ];
    } else if (res.experiment_type === "slow_vehicle_impact") {
      headers = [
        "Target Slow %", "N_slow / N", "Actual Slow %", "Actual ρ",
        "Mean J (veh/step)", "SD J", "SEM J",
        "Mean v̄ (cells/step)", "SD v̄", "SEM v̄",
      ];
    } else {
      headers = [
        res.config.sweep_parameter, "N", "Actual ρ", "Actual Slow %",
        "Mean J (veh/step)", "SD J", "SEM J",
        "Mean v̄ (cells/step)", "SD v̄", "SEM v̄",
      ];
    }

    const headRow = document.createElement("tr");
    headers.forEach((h) => {
      const th = document.createElement("th");
      th.textContent = h;
      headRow.appendChild(th);
    });
    thead.appendChild(headRow);

    res.rows.forEach((row) => {
      const tr = document.createElement("tr");
      let cells = [];
      if (res.experiment_type === "fundamental_diagram") {
        cells = [
          fmt(row.slowdown_prob, 2),
          fmt(row.target_density, 4),
          String(row.num_vehicles),
          fmt(row.actual_density, 4),
          fmtPct(row.actual_slow_fraction, 1),
          fmt(row.mean_flow, 5),
          fmt(row.flow_std, 5),
          fmt(row.flow_sem, 5),
          fmt(row.mean_speed, 4),
          fmt(row.speed_std, 4),
          fmt(row.speed_sem, 4),
        ];
      } else if (res.experiment_type === "slow_vehicle_impact") {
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
          fmtPct(row.actual_slow_fraction, 1),
          fmt(row.mean_flow, 5),
          fmt(row.flow_std, 5),
          fmt(row.flow_sem, 5),
          fmt(row.mean_speed, 4),
          fmt(row.speed_std, 4),
          fmt(row.speed_sem, 4),
        ];
      }
      cells.forEach((c) => {
        const td = document.createElement("td");
        td.textContent = c;
        tr.appendChild(td);
      });
      tbody.appendChild(tr);
    });

    document.getElementById("exp-config-json").textContent = JSON.stringify(res.config, null, 2);
  }

  function stopPolling() {
    if (pollTimer !== null) {
      clearTimeout(pollTimer);
      pollTimer = null;
    }
  }

  async function pollExperiment(jobId) {
    if (jobId !== currentJobId) return;
    try {
      const job = await API.getExperimentJob(jobId);
      if (jobId !== currentJobId) return;

      document.getElementById("exp-progress-fill").style.width = `${job.progress_percent}%`;
      document.getElementById("exp-progress-text").textContent =
        `${job.current_stage} (${job.completed_units}/${job.total_units} runs, ${job.progress_percent}%)`;
      document.getElementById("exp-elapsed").textContent =
        job.elapsed_seconds != null ? `${job.elapsed_seconds.toFixed(2)}s` : "";

      if (job.status === "queued" || job.status === "running") {
        setExpStatus("Running", "status-loading");
        pollTimer = setTimeout(() => pollExperiment(jobId), 200);
        return;
      }

      document.getElementById("btn-exp-run").disabled = false;
      document.getElementById("btn-exp-cancel").disabled = true;

      if (job.status === "completed") {
        setExpStatus("Completed", "status-completed");
        renderExperimentResults(job);
      } else if (job.status === "cancelled") {
        setExpStatus("Cancelled", "status-paused");
      } else {
        setExpStatus("Failed", "status-error");
        showError("exp-error-banner", job.error || "Experiment failed.");
      }
    } catch (err) {
      document.getElementById("btn-exp-run").disabled = false;
      document.getElementById("btn-exp-cancel").disabled = true;
      setExpStatus("Error", "status-error");
      showError("exp-error-banner", err.message);
    }
  }

  async function handleRunExperiment(event) {
    event.preventDefault();
    showError("exp-error-banner", "");
    stopPolling();

    const payload = buildExperimentPayload();
    document.getElementById("btn-exp-run").disabled = true;
    document.getElementById("btn-exp-cancel").disabled = false;
    setExpStatus("Starting", "status-loading");
    document.getElementById("exp-progress-fill").style.width = "0%";
    document.getElementById("exp-progress-text").textContent = "Submitting experiment to Python engine...";

    try {
      const job = await API.startExperiment(payload);
      currentJobId = job.job_id;
      pollExperiment(job.job_id);
    } catch (err) {
      document.getElementById("btn-exp-run").disabled = false;
      document.getElementById("btn-exp-cancel").disabled = true;
      setExpStatus("Error", "status-error");
      showError("exp-error-banner", err.message);
      document.getElementById("exp-progress-text").textContent = "Experiment rejected due to invalid parameters or limits.";
    }
  }

  async function handleCancelExperiment() {
    if (!currentJobId) return;
    document.getElementById("btn-exp-cancel").disabled = true;
    try {
      await API.cancelExperimentJob(currentJobId);
    } catch (err) {
      showError("exp-error-banner", err.message);
    }
  }

  async function handleRunVerification(event) {
    event.preventDefault();
    showError("verif-error-banner", "");
    const btn = document.getElementById("btn-verif-run");
    btn.disabled = true;
    btn.textContent = "Running Verification...";

    const payload = {
      road_length: document.getElementById("verif-L").value,
      max_speed: document.getElementById("verif-vmax").value,
      warmup_steps: document.getElementById("verif-warmup").value,
      steps: document.getElementById("verif-steps").value,
      initial_layout: document.getElementById("verif-layout").value,
      seed: document.getElementById("verif-seed").value.trim(),
    };

    try {
      const job = await API.runVerification(payload);
      const res = job.result;
      document.getElementById("verif-empty-state").classList.add("is-hidden");
      document.getElementById("verif-output").classList.remove("is-hidden");

      const passPill = document.getElementById("verif-pass-pill");
      passPill.textContent = res.all_passed ? "VERIFIED PASS" : "MISMATCH";
      passPill.className = `status-pill ${res.all_passed ? "status-completed" : "status-error"}`;

      document.getElementById("verif-rho-c").textContent = fmt(res.critical_density, 4);
      document.getElementById("verif-j-max").textContent = `${fmt(res.max_theoretical_flow, 4)} veh/step`;
      document.getElementById("verif-max-err").textContent = fmtSci(res.max_abs_flow_error);
      document.getElementById("verif-tol").textContent = fmtSci(res.tolerance);

      const jobId = encodeURIComponent(job.job_id);
      const plotUrl = `/api/experiments/${jobId}/plot/verification_comparison.png?v=${Date.now()}`;
      document.getElementById("verif-plot-img").src = plotUrl;
      document.getElementById("link-verif-png").href =
        `/api/experiments/${jobId}/plot/verification_comparison.png?download=1`;
      document.getElementById("link-verif-csv").href = `/api/experiments/${jobId}/export.csv`;
      document.getElementById("link-verif-json").href = `/api/experiments/${jobId}/export.json`;

      const tbody = document.querySelector("#verif-table tbody");
      tbody.innerHTML = "";
      res.rows.forEach((row) => {
        const tr = document.createElement("tr");
        const cells = [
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
        cells.forEach((c, idx) => {
          const td = document.createElement("td");
          td.textContent = c;
          if (idx === cells.length - 1) {
            td.style.fontWeight = "700";
            td.style.color = row.passed ? "#15803d" : "#b91c1c";
          }
          tr.appendChild(td);
        });
        tbody.appendChild(tr);
      });
    } catch (err) {
      showError("verif-error-banner", err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = "Run Deterministic Verification";
    }
  }

  function init() {
    document.querySelectorAll(".exp-tab").forEach((btn) => {
      btn.addEventListener("click", () => {
        activeExpType = btn.dataset.exp;
        document.querySelectorAll(".exp-tab").forEach((b) => b.classList.toggle("is-active", b === btn));
        document.querySelectorAll(".exp-fieldset").forEach((fs) => {
          fs.classList.toggle("is-hidden", fs.id !== `exp-fields-${activeExpType}`);
        });
        showError("exp-error-banner", "");
      });
    });

    document.getElementById("expC-param").addEventListener("change", (e) => {
      const param = e.target.value;
      document.getElementById("expC-values").value = SWEEP_DEFAULTS[param] || "";
    });

    document.getElementById("exp-form").addEventListener("submit", handleRunExperiment);
    document.getElementById("btn-exp-cancel").addEventListener("click", handleCancelExperiment);
    document.getElementById("verif-form").addEventListener("submit", handleRunVerification);
  }

  return { init };
})();
