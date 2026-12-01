/* HTML5 Canvas scientific visualization renderers (HiDPI-aware).
 * Renders strictly the exact vehicle positions, speeds, classes, and histories
 * returned by the Python Nagel-Schreckenberg engine.
 */

window.TrafficRenderer = (function () {
  "use strict";

  const SPEED_COLORS = {
    stop: "#c81e1e",
    low: "#d97706",
    mid: "#0284c7",
    high: "#15803d",
  };

  const CLASS_COLORS = {
    fast: "#1d4ed8",
    slow: "#d97706",
  };

  function colorForSpeed(speed) {
    if (speed <= 0) return SPEED_COLORS.stop;
    if (speed <= 2) return SPEED_COLORS.low;
    if (speed <= 4) return SPEED_COLORS.mid;
    return SPEED_COLORS.high;
  }

  function prepareCanvas(canvas) {
    const rect = canvas.getBoundingClientRect();
    const cssWidth = Math.max(1, Math.floor(rect.width));
    const cssHeight = Math.max(1, Math.floor(rect.height));
    const dpr = window.devicePixelRatio || 1;
    const targetW = Math.floor(cssWidth * dpr);
    const targetH = Math.floor(cssHeight * dpr);
    if (canvas.width !== targetW || canvas.height !== targetH) {
      canvas.width = targetW;
      canvas.height = targetH;
    }
    const ctx = canvas.getContext("2d");
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return { ctx, width: cssWidth, height: cssHeight };
  }

  /* Render circular periodic road and return hit-test targets for hover inspection. */
  function renderCircularRing(canvas, state) {
    const { ctx, width, height } = prepareCanvas(canvas);
    ctx.clearRect(0, 0, width, height);

    if (!state || !state.snapshot) {
      return [];
    }

    const snap = state.snapshot;
    const L = snap.road_length;
    const positions = snap.positions || [];
    const speeds = snap.speeds || [];
    const classes = snap.vehicle_classes || [];
    const maxSpeeds = snap.vehicle_max_speeds || [];
    const gaps = snap.gaps || [];

    const cx = width / 2;
    const cy = height / 2;
    const radius = Math.max(40, Math.min(width, height) * 0.37);
    const trackWidth = Math.max(16, Math.min(28, radius * 0.24));

    // Subtle track roadbed
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.strokeStyle = "#e6ecf2";
    ctx.lineWidth = trackWidth;
    ctx.stroke();

    // Crisp outer and inner ring edges
    ctx.beginPath();
    ctx.arc(cx, cy, radius + trackWidth / 2, 0, Math.PI * 2);
    ctx.strokeStyle = "#94a3b8";
    ctx.lineWidth = 1.2;
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(cx, cy, radius - trackWidth / 2, 0, Math.PI * 2);
    ctx.strokeStyle = "#94a3b8";
    ctx.lineWidth = 1.2;
    ctx.stroke();

    // Cell boundary ticks around the ring (thin for small L, sampled for very large L)
    const tickStep = L <= 120 ? 1 : Math.ceil(L / 120);
    ctx.strokeStyle = "#cbd5e1";
    ctx.lineWidth = 0.8;
    for (let c = 0; c < L; c += tickStep) {
      const angle = -Math.PI / 2 + (c / L) * Math.PI * 2;
      const rIn = radius - trackWidth / 2;
      const rOut = radius + trackWidth / 2;
      ctx.beginPath();
      ctx.moveTo(cx + rIn * Math.cos(angle), cy + rIn * Math.sin(angle));
      ctx.lineTo(cx + rOut * Math.cos(angle), cy + rOut * Math.sin(angle));
      ctx.stroke();
    }

    // Periodic boundary seam marker at cell 0 (top, 12 o'clock)
    const zeroAngle = -Math.PI / 2;
    const seamIn = radius - trackWidth / 2 - 5;
    const seamOut = radius + trackWidth / 2 + 6;
    ctx.beginPath();
    ctx.moveTo(cx + seamIn * Math.cos(zeroAngle), cy + seamIn * Math.sin(zeroAngle));
    ctx.lineTo(cx + seamOut * Math.cos(zeroAngle), cy + seamOut * Math.sin(zeroAngle));
    ctx.strokeStyle = "#1d4ed8";
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.fillStyle = "#1d4ed8";
    ctx.font = "600 10.5px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "bottom";
    ctx.fillText("Cell 0 / L", cx, cy - seamOut - 3);

    // Direction of travel arc arrow (clockwise)
    const arrowR = radius - trackWidth / 2 - 14;
    if (arrowR > 22) {
      const aStart = -Math.PI / 2 + 0.25;
      const aEnd = -Math.PI / 2 + 0.85;
      ctx.beginPath();
      ctx.arc(cx, cy, arrowR, aStart, aEnd);
      ctx.strokeStyle = "#64748b";
      ctx.lineWidth = 1.2;
      ctx.stroke();

      const tipX = cx + arrowR * Math.cos(aEnd);
      const tipY = cy + arrowR * Math.sin(aEnd);
      const tanAngle = aEnd + Math.PI / 2;
      ctx.beginPath();
      ctx.moveTo(tipX, tipY);
      ctx.lineTo(tipX - 6 * Math.cos(tanAngle - 0.5), tipY - 6 * Math.sin(tanAngle - 0.5));
      ctx.lineTo(tipX - 6 * Math.cos(tanAngle + 0.5), tipY - 6 * Math.sin(tanAngle + 0.5));
      ctx.closePath();
      ctx.fillStyle = "#64748b";
      ctx.fill();
    }

    // Center informational summary
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#16202a";
    ctx.font = "700 16px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.fillText(`t = ${snap.step}`, cx, cy - 16);

    ctx.fillStyle = "#435364";
    ctx.font = "500 11.5px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.fillText(`N = ${snap.num_vehicles} / ${L}`, cx, cy + 3);

    const rhoStr = `ρ = ${snap.actual_density.toFixed(3)}`;
    ctx.fillStyle = "#64748b";
    ctx.font = "500 11px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.fillText(rhoStr, cx, cy + 20);

    if (positions.length === 0) {
      ctx.fillStyle = "#64748b";
      ctx.font = "600 11.5px -apple-system, BlinkMacSystemFont, sans-serif";
      ctx.fillText("Empty road (N = 0)", cx, cy + 40);
      return [];
    }

    // Vehicle marker size adapts cleanly to cell arc length
    const cellArc = (2 * Math.PI * radius) / L;
    const carLen = Math.max(4, Math.min(14, cellArc * 0.78));
    const carThick = Math.max(6, Math.min(12, trackWidth * 0.56));
    const hitTargets = [];

    for (let i = 0; i < positions.length; i++) {
      const cell = positions[i];
      const v = speeds[i];
      const cls = classes[i] || 0;
      const isSlow = cls === 1;
      const angle = -Math.PI / 2 + ((cell + 0.5) / L) * Math.PI * 2;
      const vx = cx + radius * Math.cos(angle);
      const vy = cy + radius * Math.sin(angle);

      ctx.save();
      ctx.translate(vx, vy);
      ctx.rotate(angle + Math.PI / 2);

      ctx.fillStyle = colorForSpeed(v);

      if (isSlow) {
        // Slow vehicle: bold dark-bordered square block with "S" when large enough
        const side = Math.max(7, Math.min(13, Math.max(carLen, carThick)));
        ctx.fillRect(-side / 2, -side / 2, side, side);
        ctx.strokeStyle = "#0f172a";
        ctx.lineWidth = 1.8;
        ctx.strokeRect(-side / 2, -side / 2, side, side);
        if (side >= 10) {
          ctx.fillStyle = "#ffffff";
          ctx.font = "700 8px -apple-system, BlinkMacSystemFont, sans-serif";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText("S", 0, 0.5);
        }
      } else {
        // Fast vehicle: directional rounded capsule
        const halfL = carLen / 2;
        const halfT = carThick / 2;
        const r = Math.min(3, halfT * 0.65);
        ctx.beginPath();
        ctx.roundRect(-halfL, -halfT, carLen, carThick, r);
        ctx.fill();
        ctx.strokeStyle = "rgba(15, 23, 42, 0.35)";
        ctx.lineWidth = 0.8;
        ctx.stroke();
      }
      ctx.restore();

      hitTargets.push({
        index: i,
        cell,
        speed: v,
        maxSpeed: maxSpeeds[i],
        gap: gaps[i],
        vehicleClass: isSlow ? "slow" : "fast",
        x: vx,
        y: vy,
        hitRadius: Math.max(8, carLen * 0.8),
      });
    }

    return hitTargets;
  }

  /* Render bounded Space-Time diagram (x = cell 0..L-1, y = step t newest at bottom). */
  function renderSpaceTimeDiagram(canvas, state, colorMode) {
    const { ctx, width, height } = prepareCanvas(canvas);
    ctx.clearRect(0, 0, width, height);

    if (!state || !state.space_time || state.space_time.length === 0) {
      return;
    }

    const rows = state.space_time;
    const L = state.snapshot.road_length;
    const padLeft = 40;
    const padRight = 10;
    const padTop = 10;
    const padBottom = 26;

    const plotW = Math.max(1, width - padLeft - padRight);
    const plotH = Math.max(1, height - padTop - padBottom);

    // Plot area background
    ctx.fillStyle = "#f8fafc";
    ctx.fillRect(padLeft, padTop, plotW, plotH);

    const maxRows = state.space_time_capacity || 150;
    const displayRows = Math.max(rows.length, Math.min(maxRows, 40));
    const cellW = plotW / L;
    const rowH = plotH / displayRows;

    for (let rIdx = 0; rIdx < rows.length; rIdx++) {
      const row = rows[rIdx];
      const roadGrid = row.road_grid;
      const classGrid = row.class_grid;
      const y = padTop + rIdx * rowH;

      for (let c = 0; c < L; c++) {
        const speed = roadGrid[c];
        if (speed < 0) continue;
        if (colorMode === "class") {
          ctx.fillStyle = classGrid[c] === 1 ? CLASS_COLORS.slow : CLASS_COLORS.fast;
        } else {
          ctx.fillStyle = colorForSpeed(speed);
        }
        ctx.fillRect(
          padLeft + c * cellW,
          y,
          Math.max(1.2, cellW - (cellW > 4 ? 0.5 : 0)),
          Math.max(1.2, rowH - (rowH > 3 ? 0.3 : 0))
        );
      }
    }

    // Frame border
    ctx.strokeStyle = "#cbd5e1";
    ctx.lineWidth = 1;
    ctx.strokeRect(padLeft, padTop, plotW, plotH);

    // Axes labels and ticks
    ctx.fillStyle = "#475569";
    ctx.font = "500 10px ui-monospace, SFMono-Regular, Menlo, monospace";

    // X-axis ticks (0, L/2, L-1)
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillText("0", padLeft, padTop + plotH + 5);
    ctx.textAlign = "center";
    ctx.fillText(`${Math.floor(L / 2)}`, padLeft + plotW / 2, padTop + plotH + 5);
    ctx.textAlign = "right";
    ctx.fillText(`${L - 1}`, padLeft + plotW, padTop + plotH + 5);

    // Y-axis step labels (oldest visible step at top, newest at bottom)
    const firstStep = rows[0].step;
    const lastStep = rows[rows.length - 1].step;
    ctx.textAlign = "right";
    ctx.textBaseline = "top";
    ctx.fillText(`t=${firstStep}`, padLeft - 5, padTop);
    ctx.textBaseline = "bottom";
    const lastY = Math.min(padTop + plotH, padTop + rows.length * rowH);
    if (lastStep !== firstStep) {
      ctx.fillText(`t=${lastStep}`, padLeft - 5, Math.max(padTop + 14, lastY));
    }

    if (state.snapshot.num_vehicles === 0) {
      ctx.fillStyle = "#64748b";
      ctx.font = "600 11.5px -apple-system, BlinkMacSystemFont, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("Empty road (no vehicle trajectories)", padLeft + plotW / 2, padTop + plotH / 2);
    }
  }

  /* Render bounded historical line graph (skips null / undefined values honestly). */
  function renderLineChart(canvas, history, field, options) {
    const { ctx, width, height } = prepareCanvas(canvas);
    ctx.clearRect(0, 0, width, height);

    const padLeft = 38;
    const padRight = 8;
    const padTop = 8;
    const padBottom = 20;
    const plotW = Math.max(1, width - padLeft - padRight);
    const plotH = Math.max(1, height - padTop - padBottom);

    ctx.fillStyle = "#ffffff";
    ctx.fillRect(padLeft, padTop, plotW, plotH);

    // Subtle horizontal gridlines (0%, 50%, 100%)
    const yMin = options.yMin != null ? options.yMin : 0;
    const yMax = options.yMax != null ? options.yMax : 1;
    const span = Math.max(1e-6, yMax - yMin);

    ctx.strokeStyle = "#e2e8f0";
    ctx.lineWidth = 0.8;
    for (let k = 0; k <= 2; k++) {
      const y = padTop + (k / 2) * plotH;
      ctx.beginPath();
      ctx.moveTo(padLeft, y);
      ctx.lineTo(padLeft + plotW, y);
      ctx.stroke();
    }

    // Y ticks
    ctx.fillStyle = "#64748b";
    ctx.font = "500 9.5px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    ctx.fillText(options.formatTick(yMax), padLeft - 4, padTop + 4);
    ctx.fillText(options.formatTick((yMin + yMax) / 2), padLeft - 4, padTop + plotH / 2);
    ctx.fillText(options.formatTick(yMin), padLeft - 4, padTop + plotH - 2);

    ctx.strokeStyle = "#cbd5e1";
    ctx.lineWidth = 1;
    ctx.strokeRect(padLeft, padTop, plotW, plotH);

    if (!history || history.length === 0) {
      ctx.fillStyle = "#94a3b8";
      ctx.font = "500 10.5px -apple-system, BlinkMacSystemFont, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("Step or start to record data", padLeft + plotW / 2, padTop + plotH / 2);
      return;
    }

    const validPoints = [];
    for (let i = 0; i < history.length; i++) {
      const val = history[i][field];
      if (val !== null && val !== undefined && Number.isFinite(val)) {
        validPoints.push({ idx: i, step: history[i].step, val });
      }
    }

    if (validPoints.length === 0) {
      ctx.fillStyle = "#94a3b8";
      ctx.font = "500 10.5px -apple-system, BlinkMacSystemFont, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("Undefined (N/A)", padLeft + plotW / 2, padTop + plotH / 2);
      return;
    }

    const denom = Math.max(1, history.length - 1);
    ctx.beginPath();
    ctx.strokeStyle = options.color || "#1d4ed8";
    ctx.lineWidth = 1.6;
    for (let p = 0; p < validPoints.length; p++) {
      const pt = validPoints[p];
      const x = padLeft + (history.length === 1 ? plotW / 2 : (pt.idx / denom) * plotW);
      const norm = Math.max(0, Math.min(1, (pt.val - yMin) / span));
      const y = padTop + plotH - norm * plotH;
      if (p === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    }
    ctx.stroke();

    if (validPoints.length === 1) {
      const pt = validPoints[0];
      const x = padLeft + plotW / 2;
      const norm = Math.max(0, Math.min(1, (pt.val - yMin) / span));
      const y = padTop + plotH - norm * plotH;
      ctx.beginPath();
      ctx.arc(x, y, 3, 0, Math.PI * 2);
      ctx.fillStyle = options.color || "#1d4ed8";
      ctx.fill();
    }

    // X step range ticks
    ctx.fillStyle = "#64748b";
    ctx.font = "500 9.5px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.textBaseline = "top";
    ctx.textAlign = "left";
    ctx.fillText(`t=${history[0].step}`, padLeft, padTop + plotH + 4);
    ctx.textAlign = "right";
    ctx.fillText(`t=${history[history.length - 1].step}`, padLeft + plotW, padTop + plotH + 4);
  }

  return {
    renderCircularRing,
    renderSpaceTimeDiagram,
    renderLineChart,
  };
})();
