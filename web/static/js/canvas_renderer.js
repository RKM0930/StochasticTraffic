/* HTML5 Canvas scientific visualization renderers (HiDPI-aware).
 * Renders strictly the exact vehicle positions, speeds, classes, and histories
 * returned by the Python Nagel-Schreckenberg engine.
 */

window.TrafficRenderer = (function () {
  "use strict";

  const SPEED_COLORS = {
    stop: "#dc2626",
    low: "#d97706",
    mid: "#0284c7",
    high: "#16a34a",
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

  /* Render dominant circular periodic road and return hit-test targets for hover inspection. */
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
    const cy = height / 2 + 4;
    const radius = Math.max(56, Math.min(width, height) * 0.40);
    const trackWidth = Math.max(20, Math.min(34, radius * 0.22));

    // Clean roadbed ring
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.strokeStyle = "#eef2f6";
    ctx.lineWidth = trackWidth;
    ctx.stroke();

    // Subtle outer and inner edges
    ctx.beginPath();
    ctx.arc(cx, cy, radius + trackWidth / 2, 0, Math.PI * 2);
    ctx.strokeStyle = "#cbd5e1";
    ctx.lineWidth = 1.25;
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(cx, cy, radius - trackWidth / 2, 0, Math.PI * 2);
    ctx.strokeStyle = "#cbd5e1";
    ctx.lineWidth = 1.25;
    ctx.stroke();

    // Cell dividers around the ring
    const tickStep = L <= 120 ? 1 : Math.ceil(L / 120);
    ctx.strokeStyle = "#dce3ec";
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

    // Discreet periodic boundary marker at top (cell 0 / L)
    const zeroAngle = -Math.PI / 2;
    const seamIn = radius - trackWidth / 2 - 4;
    const seamOut = radius + trackWidth / 2 + 5;
    ctx.beginPath();
    ctx.moveTo(cx + seamIn * Math.cos(zeroAngle), cy + seamIn * Math.sin(zeroAngle));
    ctx.lineTo(cx + seamOut * Math.cos(zeroAngle), cy + seamOut * Math.sin(zeroAngle));
    ctx.strokeStyle = "#1d4ed8";
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.fillStyle = "#64748b";
    ctx.font = "500 10.5px -apple-system, BlinkMacSystemFont, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "bottom";
    ctx.fillText("Loop start (0)", cx, cy - seamOut - 3);

    // Subtle clockwise travel arrow inside the ring
    const arrowR = radius - trackWidth / 2 - 16;
    if (arrowR > 26) {
      const aStart = -Math.PI / 2 + 0.22;
      const aEnd = -Math.PI / 2 + 0.78;
      ctx.beginPath();
      ctx.arc(cx, cy, arrowR, aStart, aEnd);
      ctx.strokeStyle = "#94a3b8";
      ctx.lineWidth = 1.4;
      ctx.stroke();

      const tipX = cx + arrowR * Math.cos(aEnd);
      const tipY = cy + arrowR * Math.sin(aEnd);
      const tanAngle = aEnd + Math.PI / 2;
      ctx.beginPath();
      ctx.moveTo(tipX, tipY);
      ctx.lineTo(tipX - 6.5 * Math.cos(tanAngle - 0.5), tipY - 6.5 * Math.sin(tanAngle - 0.5));
      ctx.lineTo(tipX - 6.5 * Math.cos(tanAngle + 0.5), tipY - 6.5 * Math.sin(tanAngle + 0.5));
      ctx.closePath();
      ctx.fillStyle = "#94a3b8";
      ctx.fill();
    }

    // Calm center summary
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "#111827";
    ctx.font = "600 18px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.fillText(`Step ${snap.step}`, cx, cy - 10);

    ctx.fillStyle = "#6b7280";
    ctx.font = "500 12.5px -apple-system, BlinkMacSystemFont, sans-serif";
    const roadMeters = Math.round(L * 7.5);
    ctx.fillText(`${L} cells (${roadMeters} m loop)`, cx, cy + 12);

    if (positions.length === 0) {
      ctx.fillStyle = "#6b7280";
      ctx.font = "500 12px -apple-system, BlinkMacSystemFont, sans-serif";
      ctx.fillText("Empty road", cx, cy + 34);
      return [];
    }

    // Generous, classroom-legible vehicle markers
    const cellArc = (2 * Math.PI * radius) / L;
    const carLen = Math.max(5, Math.min(18, cellArc * 0.80));
    const carThick = Math.max(7, Math.min(14, trackWidth * 0.54));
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
        const side = Math.max(9, Math.min(15, Math.max(carLen, carThick)));
        ctx.fillRect(-side / 2, -side / 2, side, side);
        ctx.strokeStyle = "#0f172a";
        ctx.lineWidth = 2;
        ctx.strokeRect(-side / 2, -side / 2, side, side);
        if (side >= 11) {
          ctx.fillStyle = "#ffffff";
          ctx.font = "700 8.5px -apple-system, BlinkMacSystemFont, sans-serif";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText("S", 0, 0.5);
        }
      } else {
        const halfL = carLen / 2;
        const halfT = carThick / 2;
        const r = Math.min(4, halfT * 0.75);
        ctx.beginPath();
        ctx.roundRect(-halfL, -halfT, carLen, carThick, r);
        ctx.fill();
        ctx.strokeStyle = "rgba(15, 23, 42, 0.28)";
        ctx.lineWidth = 0.85;
        ctx.stroke();
      }
      ctx.restore();

      hitTargets.push({
        index: i,
        cell,
        speed: v,
        maxSpeed: maxSpeeds[i],
        gap: gaps[i],
        vehicleClass: isSlow ? "Slow vehicle" : "Fast car",
        x: vx,
        y: vy,
        hitRadius: Math.max(10, carLen * 0.85),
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
    const padLeft = 44;
    const padRight = 10;
    const padTop = 10;
    const padBottom = 26;

    const plotW = Math.max(1, width - padLeft - padRight);
    const plotH = Math.max(1, height - padTop - padBottom);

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

    ctx.strokeStyle = "#cbd5e1";
    ctx.lineWidth = 1;
    ctx.strokeRect(padLeft, padTop, plotW, plotH);

    ctx.fillStyle = "#64748b";
    ctx.font = "500 10.5px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.textAlign = "left";
    ctx.textBaseline = "top";
    ctx.fillText("0", padLeft, padTop + plotH + 6);
    ctx.textAlign = "center";
    ctx.fillText(`${Math.floor(L / 2)}`, padLeft + plotW / 2, padTop + plotH + 6);
    ctx.textAlign = "right";
    ctx.fillText(`${L - 1}`, padLeft + plotW, padTop + plotH + 6);

    const firstStep = rows[0].step;
    const lastStep = rows[rows.length - 1].step;
    ctx.textAlign = "right";
    ctx.textBaseline = "top";
    ctx.fillText(`t=${firstStep}`, padLeft - 6, padTop);
    ctx.textBaseline = "bottom";
    const lastY = Math.min(padTop + plotH, padTop + rows.length * rowH);
    if (lastStep !== firstStep) {
      ctx.fillText(`t=${lastStep}`, padLeft - 6, Math.max(padTop + 14, lastY));
    }

    if (state.snapshot.num_vehicles === 0) {
      ctx.fillStyle = "#6b7280";
      ctx.font = "500 12px -apple-system, BlinkMacSystemFont, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("Empty road (no vehicle trajectories)", padLeft + plotW / 2, padTop + plotH / 2);
    }
  }

  /* Render bounded historical line graph (skips null / undefined values cleanly). */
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

    const yMin = options.yMin != null ? options.yMin : 0;
    const yMax = options.yMax != null ? options.yMax : 1;
    const span = Math.max(1e-6, yMax - yMin);

    ctx.strokeStyle = "#e5e7eb";
    ctx.lineWidth = 0.8;
    for (let k = 0; k <= 2; k++) {
      const y = padTop + (k / 2) * plotH;
      ctx.beginPath();
      ctx.moveTo(padLeft, y);
      ctx.lineTo(padLeft + plotW, y);
      ctx.stroke();
    }

    ctx.fillStyle = "#6b7280";
    ctx.font = "500 9.5px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    ctx.fillText(options.formatTick(yMax), padLeft - 4, padTop + 4);
    ctx.fillText(options.formatTick((yMin + yMax) / 2), padLeft - 4, padTop + plotH / 2);
    ctx.fillText(options.formatTick(yMin), padLeft - 4, padTop + plotH - 2);

    ctx.strokeStyle = "#d1d5db";
    ctx.lineWidth = 1;
    ctx.strokeRect(padLeft, padTop, plotW, plotH);

    if (!history || history.length === 0) {
      ctx.fillStyle = "#9ca3af";
      ctx.font = "500 10.5px -apple-system, BlinkMacSystemFont, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("Start simulation to record history", padLeft + plotW / 2, padTop + plotH / 2);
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
      ctx.fillStyle = "#9ca3af";
      ctx.font = "500 10.5px -apple-system, BlinkMacSystemFont, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("Not applicable (empty road)", padLeft + plotW / 2, padTop + plotH / 2);
      return;
    }

    const denom = Math.max(1, history.length - 1);
    ctx.beginPath();
    ctx.strokeStyle = options.color || "#1d4ed8";
    ctx.lineWidth = 1.7;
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

    ctx.fillStyle = "#6b7280";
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
