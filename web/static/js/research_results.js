/* Research Results Page Controller.
 * Loads authoritative precomputed study artifacts from GET /api/research/results
 * (never hardcoding numerical findings) and provides a single-click live
 * verification check via POST /api/verification/run.
 */

window.TrafficResearch = (function () {
  "use strict";

  const API = window.TrafficAPI;
  const Renderer = window.TrafficRenderer;

  let researchData = null;
  let isLoading = false;
  let loadFailed = false;

  function fmt(val, digits) {
    if (val === null || val === undefined || !Number.isFinite(val)) return "N/A";
    return Number(val).toFixed(digits);
  }

  function fmtSci(val) {
    if (val === null || val === undefined || !Number.isFinite(val)) return "N/A";
    return Number(val).toExponential(2);
  }

  function pctChange(fromVal, toVal) {
    if (!Number.isFinite(fromVal) || fromVal === 0 || !Number.isFinite(toVal)) return "N/A";
    const delta = ((toVal - fromVal) / fromVal) * 100;
    return `${delta >= 0 ? "+" : ""}${delta.toFixed(1)}%`;
  }

  function showResearchError(msg) {
    const el = document.getElementById("research-error");
    if (!el) return;
    if (!msg) {
      el.textContent = "";
      el.classList.add("is-hidden");
    } else {
      el.textContent = msg;
      el.classList.remove("is-hidden");
    }
  }

  function buildStatCards(containerId, items) {
    const container = document.getElementById(containerId);
    if (!container) return;
    container.innerHTML = "";
    items.forEach((item) => {
      const div = document.createElement("div");
      div.className = "stat-item";

      const lbl = document.createElement("span");
      lbl.className = "stat-label";
      lbl.textContent = item.label;

      const val = document.createElement("span");
      val.className = "stat-value mono";
      val.textContent = item.value;

      const note = document.createElement("span");
      note.className = "stat-note";
      note.textContent = item.note;

      div.appendChild(lbl);
      div.appendChild(val);
      div.appendChild(note);
      container.appendChild(div);
    });
  }

  function buildTakeawayList(containerId, htmlItems) {
    const ul = document.getElementById(containerId);
    if (!ul) return;
    ul.innerHTML = "";
    htmlItems.forEach((html) => {
      const li = document.createElement("li");
      li.innerHTML = html;
      ul.appendChild(li);
    });
  }

  /* ==================== Populate Authoritative Text & Summaries ==================== */
  function populateSummaries(data) {
    const prov = data.provenance || {};
    const provEl = document.getElementById("research-provenance");
    if (provEl) {
      const stamp = prov.generated_at_utc ? prov.generated_at_utc.slice(0, 10) : "recorded";
      provEl.textContent =
        `Source: ${prov.artifact_directory || "research/data/aggregated/"} · ` +
        `Master seed: ${prov.master_seed || "20260401"} · Generated: ${stamp}. ` +
        `Results reflect verified computational experiments on the idealized model (not empirical highway data).`;
    }

    // Area 1: Experiments A & B
    const peaks = data.exp_a.peak_summary || [];
    const peak0 = peaks.find((p) => Math.abs(p.slowdown_prob - 0.0) < 1e-9);
    const peak2 = peaks.find((p) => Math.abs(p.slowdown_prob - 0.2) < 1e-9);
    const peak4 = peaks.find((p) => Math.abs(p.slowdown_prob - 0.4) < 1e-9);

    const bRows = data.exp_b.rows || [];
    const findB = (regime, p) =>
      bRows.find((r) => r.regime === regime && Math.abs(r.slowdown_prob - p) < 1e-9);
    const mod0 = findB("Moderate", 0.0);
    const mod30 = findB("Moderate", 0.3);
    const light0 = findB("Light", 0.0);
    const light50 = findB("Light", 0.5);
    const heavy0 = findB("Heavy", 0.0);
    const heavy30 = findB("Heavy", 0.3);

    buildStatCards("area1-highlights", [
      {
        label: "Deterministic Peak Flow (p = 0.0)",
        value: peak0 ? `${fmt(peak0.peak_flow_mean, 3)} veh/step` : "N/A",
        note: peak0
          ? `${Math.round(peak0.peak_flow_mean * 3600).toLocaleString()} veh/h at \u03C1 = ${fmt(peak0.peak_density, 3)}`
          : "",
      },
      {
        label: "Stochastic Peak Flow (p = 0.4)",
        value: peak4 ? `${fmt(peak4.peak_flow_mean, 3)} veh/step` : "N/A",
        note:
          peak0 && peak4
            ? `${pctChange(peak0.peak_flow_mean, peak4.peak_flow_mean)} capacity at \u03C1 = ${fmt(peak4.peak_density, 2)}`
            : "",
      },
      {
        label: "Moderate Traffic Sensitivity (p = 0 \u2192 0.3)",
        value: mod0 && mod30 ? pctChange(mod0.flow_mean, mod30.flow_mean) : "N/A",
        note:
          mod0 && mod30
            ? `Flow drops ${fmt(mod0.flow_mean, 3)} \u2192 ${fmt(mod30.flow_mean, 3)} veh/step at \u03C1 = 0.20`
            : "",
      },
    ]);

    buildTakeawayList("area1-takeaways", [
      `<strong>Rise and breakdown with density:</strong> At low density, adding vehicles increases flow linearly because gaps are wide. Past critical density, vehicles interact, average speed drops sharply, and flow falls steadily toward zero at complete gridlock (&rho; = 1.0).`,
      peak0 && peak2 && peak4
        ? `<strong>Random braking reduces capacity and triggers earlier jams:</strong> Increasing random braking from p = 0.0 to p = 0.2 and p = 0.4 reduces peak flow by <strong>${pctChange(peak0.peak_flow_mean, peak2.peak_flow_mean)}</strong> and <strong>${pctChange(peak0.peak_flow_mean, peak4.peak_flow_mean)}</strong>, while shifting the peak from &rho; = ${fmt(peak0.peak_density, 3)} down to &rho; = ${fmt(peak4.peak_density, 2)}.`
        : `<strong>Random braking reduces capacity:</strong> Higher braking probabilities lower peak flow and shift congestion onset to lower densities.`,
      light0 && light50 && mod0 && mod30 && heavy0 && heavy30
        ? `<strong>Regime-dependent braking sensitivity:</strong> Moderate traffic (&rho; = 0.20) loses <strong>${pctChange(mod0.flow_mean, mod30.flow_mean)}</strong> flow by p = 0.30, whereas light traffic (&rho; = 0.08) loses only <strong>${pctChange(light0.flow_mean, light50.flow_mean)}</strong> up to p = 0.50 before breaking down at higher braking; heavy traffic (&rho; = 0.50) is already space-constrained (${fmt(heavy0.flow_mean, 3)} &rarr; ${fmt(heavy30.flow_mean, 3)} veh/step). At p = 1.0 from rest, acceleration and braking cancel so vehicles do not move.`
        : `<strong>Regime-dependent braking sensitivity:</strong> Moderate traffic is most immediately sensitive to random braking.`,
    ]);

    // Area 2: Experiment C
    const cRows = data.exp_c.rows || [];
    const findC = (label, frac) =>
      cRows.find((r) => r.density_label === label && Math.abs(r.actual_slow_fraction - frac) < 1e-6);
    const cLight0 = findC("Light", 0.0);
    const cLight10 = findC("Light", 0.1);
    const cLight100 = findC("Light", 1.0);
    const cLowMod0 = findC("Low-Moderate", 0.0);
    const cLowMod10 = findC("Low-Moderate", 0.1);
    const cHeavy0 = findC("Heavy", 0.0);
    const cHeavy100 = findC("Heavy", 1.0);

    buildStatCards("area2-highlights", [
      {
        label: "Light Traffic (N = 20): 0% \u2192 10% Slow",
        value: cLight0 && cLight10 ? pctChange(cLight0.flow_mean, cLight10.flow_mean) : "N/A",
        note:
          cLight0 && cLight10
            ? `Replacing 2 of 20 cars drops flow ${fmt(cLight0.flow_mean, 3)} \u2192 ${fmt(cLight10.flow_mean, 3)}`
            : "",
      },
      {
        label: "Low-Moderate (N = 40): 0% \u2192 10% Slow",
        value: cLowMod0 && cLowMod10 ? pctChange(cLowMod0.flow_mean, cLowMod10.flow_mean) : "N/A",
        note:
          cLowMod0 && cLowMod10
            ? `Replacing 4 of 40 cars drops flow ${fmt(cLowMod0.flow_mean, 3)} \u2192 ${fmt(cLowMod10.flow_mean, 3)}`
            : "",
      },
      {
        label: "Heavy Traffic (N = 120): 0% \u2192 100% Slow",
        value: cHeavy0 && cHeavy100 ? pctChange(cHeavy0.flow_mean, cHeavy100.flow_mean) : "N/A",
        note:
          cHeavy0 && cHeavy100
            ? `Flow stays nearly flat (${fmt(cHeavy0.flow_mean, 3)} vs. ${fmt(cHeavy100.flow_mean, 3)})`
            : "",
      },
    ]);

    buildTakeawayList("area2-takeaways", [
      `<strong>Controlled replacement (fixed total vehicle count N):</strong> At each density, total vehicle count <em>N</em> stays strictly fixed; increasing slow share replaces fast cars (v<sub>max</sub> = 5) with slower vehicles (v<sub>max</sub> = 3) rather than adding extra traffic.`,
      cLight0 && cLight10 && cLight100
        ? `<strong>Severe moving-bottleneck effect in light traffic:</strong> Because overtaking is forbidden on a single lane, fast vehicles queue behind slow leaders. At &rho; = 0.067 (N = 20), replacing just 10% of vehicles with slow ones reduces flow by <strong>${pctChange(cLight0.flow_mean, cLight10.flow_mean)}</strong> and pulls fast cars&rsquo; speed (${fmt(cLight10.fast_speed_mean, 2)} cells/step) down to match slow vehicles (${fmt(cLight10.slow_speed_mean, 2)} cells/step), accounting for almost the entire drop to 100% slow (${fmt(cLight100.flow_mean, 3)} veh/step).`
        : `<strong>Severe moving-bottleneck effect in light traffic:</strong> Without overtaking, even 10% slow vehicles forces fast vehicles into slower platoons.`,
      cHeavy0 && cHeavy100
        ? `<strong>Minimal effect in heavy congestion:</strong> At &rho; = 0.40 (N = 120), tight spacing already holds average speed near ${fmt(cHeavy0.speed_mean, 2)} cells/step—far below the slow speed limit of 3—so flow changes by only <strong>${pctChange(cHeavy0.flow_mean, cHeavy100.flow_mean)}</strong> across 0%&ndash;100% slow vehicles.`
        : `<strong>Minimal effect in heavy congestion:</strong> Limited space already constrains speed below the slow vehicle speed limit.`,
    ]);

    // Area 3: Experiments D, E, F
    const expD = data.exp_d;
    const dSummaryEl = document.getElementById("exp-d-summary-text");
    if (dSummaryEl) {
      const statusTxt = expD.deterministic_all_passed ? "All passed" : "Check failed";
      dSummaryEl.textContent =
        `${statusTxt}: ${expD.deterministic_case_count} / ${expD.deterministic_case_count} deterministic cases ` +
        `(L = ${expD.config.deterministic_road_length}, v_max \u2208 {${expD.config.deterministic_max_speeds.join(", ")}}, random & clustered starts) ` +
        `match exact flow J(\u03C1) = min(\u03C1 v_max, 1 \u2212 \u03C1) with max |error| = ${fmtSci(expD.deterministic_max_abs_flow_error)} ` +
        `(tolerance ${fmtSci(expD.config.tolerance)}).`;
    }

    const warmRows = data.exp_e.warmup_rows || [];
    const wRand0 = warmRows.find((r) => r.initial_layout === "random" && r.warmup_steps === 0);
    const wClus0 = warmRows.find((r) => r.initial_layout === "clustered" && r.warmup_steps === 0);
    const wRand600 = warmRows.find((r) => r.initial_layout === "random" && r.warmup_steps === 600);
    const wClus600 = warmRows.find((r) => r.initial_layout === "clustered" && r.warmup_steps === 600);

    const measRows = data.exp_e.measurement_rows || [];
    const meas1000 = measRows.find((r) => r.measurement_steps === 1000);
    const corrRatio =
      meas1000 && meas1000.mean_naive_within_run_se > 0
        ? meas1000.flow_std / meas1000.mean_naive_within_run_se
        : null;

    const fRows = data.exp_f.rows || [];
    const findF = (rho, L) =>
      fRows.find((r) => Math.abs(r.actual_density - rho) < 1e-6 && r.road_length === L);
    const f50 = findF(0.2, 50);
    const f300 = findF(0.2, 300);
    const f1000 = findF(0.2, 1000);

    buildTakeawayList("area3-takeaways", [
      wRand0 && wClus0 && wRand600 && wClus600
        ? `<strong>Why warm-up steps are discarded:</strong> Without warm-up (T<sub>warm</sub> = 0), starting from a clustered jam biases flow by <strong>${pctChange(wRand0.flow_mean, wClus0.flow_mean)}</strong> relative to a random start. Discarding 600 steps (2L) brings both starts within <strong>${Math.abs(((wClus600.flow_mean - wRand600.flow_mean) / wRand600.flow_mean) * 100).toFixed(2)}%</strong> with overlapping 95% CIs.`
        : `<strong>Why warm-up steps are discarded:</strong> Initial transient bias disappears after 400&ndash;600 warm-up steps.`,
      meas1000 && corrRatio
        ? `<strong>Why 30 independent runs are necessary:</strong> Consecutive time steps within one run are strongly correlated (lag-1 autocorrelation r<sub>1</sub> = ${fmt(meas1000.mean_lag1_flow_autocorr, 3)} at T = 1000). A naive single-run error estimate underestimates uncertainty by <strong>${corrRatio.toFixed(1)}&times;</strong>, so every stochastic condition averages 30 independent seeded runs over 1,000 measurement steps.`
        : `<strong>Why independent runs are necessary:</strong> Strong temporal correlation between adjacent steps requires independent replications for valid confidence intervals.`,
      f50 && f300 && f1000
        ? `<strong>Why the 300-cell road baseline was chosen:</strong> Short rings (L = 50) inflate flow by <strong>${pctChange(f1000.flow_mean, f50.flow_mean)}</strong> at &rho; = 0.20, whereas L = 300 matches L = 1,000 within <strong>${Math.abs(((f300.flow_mean - f1000.flow_mean) / f1000.flow_mean) * 100).toFixed(2)}%</strong> while making all study densities and slow shares exact integer vehicle counts.`
        : `<strong>Why L = 300 was chosen:</strong> Matches large-ring behavior closely while keeping study vehicle counts exact.`,
    ]);
  }

  /* ==================== Render All Research Plots ==================== */
  function renderCharts() {
    if (!researchData) return;
    if (!document.getElementById("page-research").classList.contains("is-active")) return;

    const exact5 = researchData.exact_references["5"];
    const aRows = researchData.exp_a.rows;
    const aProbs = researchData.exp_a.config.slowdown_probs;

    // 1. Exp A: Flow vs Density
    const expAFlowSeries = [
      {
        label: "Exact flow, p = 0",
        color: "ref",
        dashed: true,
        marker: false,
        lineWidth: 1.35,
        points: exact5.densities.map((x, idx) => ({ x, y: exact5.flows[idx] })),
      },
      ...aProbs.map((p, idx) => ({
        label: `p = ${p.toFixed(1)}`,
        colorIndex: idx,
        points: aRows
          .filter((r) => Math.abs(r.slowdown_prob - p) < 1e-9)
          .sort((a, b) => a.actual_density - b.actual_density)
          .map((r) => ({ x: r.actual_density, y: r.flow_mean, yErr: r.flow_ci95_half || 0 })),
      })),
    ];

    Renderer.renderXYPlot(document.getElementById("chart-exp-a-flow"), {
      xMin: 0,
      xMax: 1,
      yMin: 0,
      yMax: 0.92,
      xLabel: "Vehicle Density \u03C1 = N / L (veh/cell)",
      yLabel: "Traffic Flow J (veh/step)",
      vGuides: [{ x: exact5.critical_density, label: "\u03C1c = 1/6", align: "left", yOffset: 6 }],
      legendPos: "top-right",
      series: expAFlowSeries,
    });

    // 2. Exp A: Speed vs Density
    const expASpeedSeries = [
      {
        label: "Exact speed, p = 0",
        color: "ref",
        dashed: true,
        marker: false,
        lineWidth: 1.35,
        points: exact5.densities
          .map((x, idx) => ({ x, y: exact5.speeds[idx] }))
          .filter((pt) => pt.x >= 0.015 && pt.y !== null),
      },
      ...aProbs.map((p, idx) => ({
        label: `p = ${p.toFixed(1)}`,
        colorIndex: idx,
        points: aRows
          .filter((r) => Math.abs(r.slowdown_prob - p) < 1e-9 && r.speed_mean !== null)
          .sort((a, b) => a.actual_density - b.actual_density)
          .map((r) => ({ x: r.actual_density, y: r.speed_mean, yErr: r.speed_ci95_half || 0 })),
      })),
    ];

    Renderer.renderXYPlot(document.getElementById("chart-exp-a-speed"), {
      xMin: 0,
      xMax: 1,
      yMin: 0,
      yMax: 5.4,
      xLabel: "Vehicle Density \u03C1 = N / L (veh/cell)",
      yLabel: "Average Speed v\u0304 (cells/step)",
      vGuides: [{ x: exact5.critical_density, label: "\u03C1c = 1/6", align: "left", yOffset: 6 }],
      legendPos: "top-right",
      series: expASpeedSeries,
    });

    // 3 & 4. Exp B: Flow & Speed vs Random Braking Probability p
    const bRows = researchData.exp_b.rows;
    const bRegimes = researchData.exp_b.config.regimes;

    Renderer.renderXYPlot(document.getElementById("chart-exp-b-flow"), {
      xMin: 0,
      xMax: 1,
      yMin: 0,
      yMax: 0.88,
      xLabel: "Random Braking Probability p",
      yLabel: "Traffic Flow J (veh/step)",
      legendPos: "top-right",
      series: bRegimes.map((reg, idx) => ({
        label: `${reg.label} (\u03C1 = ${reg.density.toFixed(2)})`,
        colorIndex: idx,
        points: bRows
          .filter((r) => r.regime === reg.label)
          .sort((a, b) => a.slowdown_prob - b.slowdown_prob)
          .map((r) => ({ x: r.slowdown_prob, y: r.flow_mean, yErr: r.flow_ci95_half || 0 })),
      })),
    });

    Renderer.renderXYPlot(document.getElementById("chart-exp-b-speed"), {
      xMin: 0,
      xMax: 1,
      yMin: 0,
      yMax: 5.4,
      xLabel: "Random Braking Probability p",
      yLabel: "Average Speed v\u0304 (cells/step)",
      legendPos: "top-right",
      series: bRegimes.map((reg, idx) => ({
        label: `${reg.label} (\u03C1 = ${reg.density.toFixed(2)})`,
        colorIndex: idx,
        points: bRows
          .filter((r) => r.regime === reg.label)
          .sort((a, b) => a.slowdown_prob - b.slowdown_prob)
          .map((r) => ({ x: r.slowdown_prob, y: r.speed_mean, yErr: r.speed_ci95_half || 0 })),
      })),
    });

    // 5 & 6. Exp C: Flow & Speed vs Slow-Vehicle Share (%)
    const cRows = researchData.exp_c.rows;
    const cDensities = researchData.exp_c.config.densities;

    Renderer.renderXYPlot(document.getElementById("chart-exp-c-flow"), {
      xMin: 0,
      xMax: 100,
      yMin: 0,
      yMax: 0.52,
      xTicks: [0, 20, 40, 60, 80, 100],
      formatX: (v) => `${Math.round(v)}%`,
      xLabel: "Slow-Vehicle Share (%) [fixed N]",
      yLabel: "Traffic Flow J (veh/step)",
      legendPos: "bottom-left",
      series: cDensities.map((d, idx) => ({
        label: `${d.label} (N = ${d.num_vehicles})`,
        colorIndex: idx,
        points: cRows
          .filter((r) => r.density_label === d.label)
          .sort((a, b) => a.actual_slow_fraction - b.actual_slow_fraction)
          .map((r) => ({
            x: r.actual_slow_fraction * 100,
            y: r.flow_mean,
            yErr: r.flow_ci95_half || 0,
          })),
      })),
    });

    Renderer.renderXYPlot(document.getElementById("chart-exp-c-speed"), {
      xMin: 0,
      xMax: 100,
      yMin: 0,
      yMax: 5.0,
      xTicks: [0, 20, 40, 60, 80, 100],
      formatX: (v) => `${Math.round(v)}%`,
      xLabel: "Slow-Vehicle Share (%) [fixed N]",
      yLabel: "Average Speed v\u0304 (cells/step)",
      legendPos: "top-right",
      series: cDensities.map((d, idx) => ({
        label: `${d.label} (N = ${d.num_vehicles})`,
        colorIndex: idx,
        points: cRows
          .filter((r) => r.density_label === d.label)
          .sort((a, b) => a.actual_slow_fraction - b.actual_slow_fraction)
          .map((r) => ({
            x: r.actual_slow_fraction * 100,
            y: r.speed_mean,
            yErr: r.speed_ci95_half || 0,
          })),
      })),
    });

    // 7. Exp D: Deterministic Verification (v_max = 1, 3, 5)
    const detRows = researchData.exp_d.deterministic_rows;
    const detSpeeds = researchData.exp_d.config.deterministic_max_speeds;
    const detSeries = [];
    detSpeeds.forEach((vmax, idx) => {
      const ref = researchData.exact_references[String(vmax)];
      if (ref) {
        detSeries.push({
          label: `Exact, vmax = ${vmax}`,
          colorIndex: idx,
          marker: false,
          lineWidth: 1.4,
          points: ref.densities.map((x, i) => ({ x, y: ref.flows[i] })),
        });
      }
      const pts = detRows
        .filter((r) => r.max_speed === vmax && r.initial_layout === "clustered")
        .sort((a, b) => a.actual_density - b.actual_density)
        .map((r) => ({ x: r.actual_density, y: r.simulated_flow }));
      detSeries.push({
        label: null,
        colorIndex: idx,
        scatterOnly: true,
        markerSize: 3.7,
        points: pts,
      });
    });

    Renderer.renderXYPlot(document.getElementById("chart-exp-d-det"), {
      xMin: 0,
      xMax: 1,
      yMin: 0,
      yMax: 0.92,
      xLabel: "Vehicle Density \u03C1 = N / L (veh/cell)",
      yLabel: "Traffic Flow J (veh/step)",
      legendPos: "top-right",
      series: detSeries,
    });

    // 8. Exp E1: Warm-Up Convergence
    const warmRows = researchData.exp_e.warmup_rows;
    Renderer.renderXYPlot(document.getElementById("chart-exp-e-warmup"), {
      xMin: 0,
      xMax: 1550,
      yMin: 0.404,
      yMax: 0.446,
      xTicks: [0, 300, 600, 900, 1200, 1500],
      yTicks: [0.405, 0.415, 0.425, 0.435, 0.445],
      formatY: (v) => v.toFixed(3),
      xLabel: "Warm-Up Steps Discarded",
      yLabel: "Mean Flow J (veh/step)",
      vGuides: [{ x: 600, label: "Warm-up = 600", align: "left", yOffset: 6 }],
      legendPos: "bottom-right",
      series: [
        {
          label: "Random start",
          colorIndex: 0,
          points: warmRows
            .filter((r) => r.initial_layout === "random")
            .sort((a, b) => a.warmup_steps - b.warmup_steps)
            .map((r) => ({ x: r.warmup_steps, y: r.flow_mean, yErr: r.flow_ci95_half || 0 })),
        },
        {
          label: "Clustered jam start",
          colorIndex: 1,
          points: warmRows
            .filter((r) => r.initial_layout === "clustered")
            .sort((a, b) => a.warmup_steps - b.warmup_steps)
            .map((r) => ({ x: r.warmup_steps, y: r.flow_mean, yErr: r.flow_ci95_half || 0 })),
        },
      ],
    });

    // 9. Exp E2: Autocorrelation Bias & Ensemble Precision (log-log)
    const measRows = [...researchData.exp_e.measurement_rows].sort(
      (a, b) => a.measurement_steps - b.measurement_steps
    );
    Renderer.renderXYPlot(document.getElementById("chart-exp-e-meas"), {
      xScale: "log",
      yScale: "log",
      xMin: 40,
      xMax: 5000,
      yMin: 0.00045,
      yMax: 0.032,
      xTicks: [50, 100, 500, 1000, 4000],
      yTicks: [0.001, 0.01],
      formatY: (v) => (v === 0.01 ? "1e-2" : "1e-3"),
      xLabel: "Measurement Duration T (steps, log)",
      yLabel: "Flow Uncertainty (veh/step, log)",
      legendPos: "bottom-left",
      series: [
        {
          label: "True single-run SD (30 runs)",
          colorIndex: 0,
          points: measRows.map((r) => ({ x: r.measurement_steps, y: r.flow_std })),
        },
        {
          label: "Ensemble 95% t-CI half-width",
          colorIndex: 2,
          points: measRows.map((r) => ({ x: r.measurement_steps, y: r.flow_ci95_half })),
        },
        {
          label: "Naive single-run SE (biased)",
          colorIndex: 3,
          dashed: true,
          points: measRows.map((r) => ({ x: r.measurement_steps, y: r.mean_naive_within_run_se })),
        },
      ],
    });

    // 10. Exp F: Finite-Size Sensitivity
    const fRows = researchData.exp_f.rows;
    const fDensities = researchData.exp_f.config.densities;
    Renderer.renderXYPlot(document.getElementById("chart-exp-f-size"), {
      xScale: "log",
      xMin: 42,
      xMax: 1180,
      yMin: 0.34,
      yMax: 0.455,
      xTicks: [50, 100, 200, 300, 500, 1000],
      yTicks: [0.35, 0.38, 0.41, 0.44],
      formatY: (v) => v.toFixed(2),
      xLabel: "Road Length L (cells, log scale)",
      yLabel: "Mean Flow J (veh/step)",
      vGuides: [{ x: 300, label: "Baseline L = 300", align: "left", yOffset: 6 }],
      legendPos: "center-right",
      series: fDensities.map((rho, idx) => ({
        label: `\u03C1 = ${rho.toFixed(2)} (exact)`,
        colorIndex: idx,
        points: fRows
          .filter((r) => Math.abs(r.actual_density - rho) < 1e-6)
          .sort((a, b) => a.road_length - b.road_length)
          .map((r) => ({ x: r.road_length, y: r.flow_mean, yErr: r.flow_ci95_half || 0 })),
      })),
    });
  }

  /* ==================== Live Verification Check ==================== */
  async function runLiveVerification() {
    const btn = document.getElementById("btn-run-verification");
    const prog = document.getElementById("live-verif-progress");
    const errEl = document.getElementById("live-verif-error");
    const resBox = document.getElementById("live-verif-result");

    btn.disabled = true;
    prog.classList.remove("is-hidden");
    errEl.classList.add("is-hidden");
    errEl.textContent = "";

    try {
      const job = await API.runVerification({
        road_length: 120,
        max_speed: 5,
        warmup_steps: 240,
        steps: 100,
        initial_layout: "clustered",
        seed: 42,
      });

      const res = job.result;
      if (!res || !Array.isArray(res.rows)) {
        throw new Error("Verification returned an incomplete result.");
      }

      const passedCount = res.rows.filter((r) => r.passed === true).length;
      const totalCount = res.rows.length;
      const allPassed = res.all_passed === true && passedCount === totalCount && totalCount > 0;

      const badge = document.getElementById("live-verif-badge");
      badge.textContent = allPassed ? "VERIFIED PASS" : "VERIFICATION FAILED";
      badge.classList.toggle("is-fail", !allPassed);

      const nowStr = new Date().toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
      });
      document.getElementById("live-verif-meta").textContent =
        `Computed live in this session (${nowStr}) \u00B7 L = ${res.config.road_length}, vmax = ${res.config.max_speed}, p = 0`;

      document.getElementById("lv-cases").textContent = `${passedCount} / ${totalCount}`;
      document.getElementById("lv-rho-c").textContent = fmt(res.critical_density, 4);
      document.getElementById("lv-j-max").textContent = `${fmt(res.max_theoretical_flow, 4)} veh/step`;
      document.getElementById("lv-max-err").textContent = fmtSci(res.max_abs_flow_error);

      resBox.classList.remove("is-hidden");
    } catch (err) {
      resBox.classList.add("is-hidden");
      errEl.textContent = err.message || "Live verification failed.";
      errEl.classList.remove("is-hidden");
    } finally {
      btn.disabled = false;
      prog.classList.add("is-hidden");
    }
  }

  /* ==================== Lifecycle ==================== */
  async function loadIfNeeded() {
    if (researchData || isLoading) return;
    isLoading = true;
    showResearchError("");
    try {
      researchData = await API.getResearchResults();
      loadFailed = false;
      populateSummaries(researchData);
      renderCharts();
    } catch (err) {
      loadFailed = true;
      showResearchError(`Failed to load research artifacts: ${err.message}`);
    } finally {
      isLoading = false;
    }
  }

  function init() {
    const btn = document.getElementById("btn-run-verification");
    if (btn) {
      btn.addEventListener("click", runLiveVerification);
    }
    // Preload authoritative artifacts cleanly in the background so tab switch is instant.
    loadIfNeeded();
  }

  function onShow() {
    if (loadFailed) {
      researchData = null;
    }
    if (!researchData) {
      loadIfNeeded();
    } else {
      renderCharts();
    }
  }

  function redraw() {
    if (researchData) {
      renderCharts();
    }
  }

  return { init, onShow, redraw };
})();
