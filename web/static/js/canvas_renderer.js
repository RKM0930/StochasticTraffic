/* HiDPI HTML5 Canvas renderers for Stochastic Traffic Flow.
 * Strictly visualizes exact simulation states and authoritative research data
 * returned by the Python backend. Reads all colors from CSS custom properties
 * so Light and Dark themes stay synchronized without mutating simulation state.
 */

window.TrafficRenderer = (function () {
  "use strict";

  const MARKERS = ["circle", "square", "triangle", "diamond", "inv-triangle"];

  function getThemeTokens() {
    const cs = getComputedStyle(document.documentElement);
    const get = (name, fallback) => {
      const val = cs.getPropertyValue(name);
      return val ? val.trim() : fallback;
    };
    return {
      vStop: get("--v-stop", "#c82829"),
      vLow: get("--v-low", "#c87400"),
      vMid: get("--v-mid", "#0b74b8"),
      vHigh: get("--v-high", "#1b873f"),
      classFast: get("--class-fast", "#1e4fa3"),
      classSlow: get("--class-slow", "#c87400"),
      road: get("--canvas-road", "#eceff4"),
      roadEdge: get("--canvas-road-edge", "#bcc5d2"),
      cellTick: get("--canvas-cell-tick", "#d5dce6"),
      seam: get("--canvas-seam", "#1e4fa3"),
      arrow: get("--canvas-arrow", "#7b8798"),
      slowStroke: get("--canvas-slow-stroke", "#111827"),
      fastStroke: get("--canvas-fast-stroke", "rgba(17, 24, 39, 0.30)"),
      stopRing: get("--canvas-stop-ring", "#7f1d1d"),
      plotBg: get("--canvas-plot-bg", "#fbfcfd"),
      grid: get("--canvas-grid", "#e2e7ee"),
      axis: get("--canvas-axis", "#98a4b5"),
      text: get("--canvas-text", "#141920"),
      muted: get("--canvas-muted", "#5a6678"),
      surface: get("--surface", "#ffffff"),
      border: get("--border", "#dfe3e8"),
      series: [
        get("--series-0", "#1e4fa3"),
        get("--series-1", "#c86d0a"),
        get("--series-2", "#0f766e"),
        get("--series-3", "#b42318"),
        get("--series-4", "#6d28d9"),
      ],
      seriesRef: get("--series-ref", "#475569"),
    };
  }

  function colorForSpeed(speed, tokens) {
    if (speed <= 0) return tokens.vStop;
    if (speed <= 2) return tokens.vLow;
    if (speed <= 4) return tokens.vMid;
    return tokens.vHigh;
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

  /* ==================== Circular Periodic Road ==================== */
  function renderCircularRing(canvas, state) {
    const { ctx, width, height } = prepareCanvas(canvas);
    ctx.clearRect(0, 0, width, height);

    if (!state || !state.snapshot) return;

    const T = getThemeTokens();
    const snap = state.snapshot;
    const L = snap.road_length;
    const positions = snap.positions || [];
    const speeds = snap.speeds || [];
    const classes = snap.vehicle_classes || [];

    const cx = width / 2;
    const cy = height / 2 + 8;
    const radius = Math.max(54, Math.min(width * 0.41, (height - 26) * 0.42));
    const trackWidth = Math.max(18, Math.min(34, radius * 0.22));

    // Roadbed ring
    ctx.beginPath();
    ctx.arc(cx, cy, radius, 0, Math.PI * 2);
    ctx.strokeStyle = T.road;
    ctx.lineWidth = trackWidth;
    ctx.stroke();

    // Outer and inner road edges
    ctx.beginPath();
    ctx.arc(cx, cy, radius + trackWidth / 2, 0, Math.PI * 2);
    ctx.strokeStyle = T.roadEdge;
    ctx.lineWidth = 1.2;
    ctx.stroke();

    ctx.beginPath();
    ctx.arc(cx, cy, radius - trackWidth / 2, 0, Math.PI * 2);
    ctx.strokeStyle = T.roadEdge;
    ctx.lineWidth = 1.2;
    ctx.stroke();

    // Cell boundary ticks (subsampled cleanly for long roads)
    const tickStep = L <= 120 ? 1 : Math.ceil(L / 120);
    ctx.strokeStyle = T.cellTick;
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

    // Periodic boundary marker at 12 o'clock (Cell 0)
    const zeroAngle = -Math.PI / 2;
    const seamIn = radius - trackWidth / 2 - 4;
    const seamOut = radius + trackWidth / 2 + 5;
    ctx.beginPath();
    ctx.moveTo(cx + seamIn * Math.cos(zeroAngle), cy + seamIn * Math.sin(zeroAngle));
    ctx.lineTo(cx + seamOut * Math.cos(zeroAngle), cy + seamOut * Math.sin(zeroAngle));
    ctx.strokeStyle = T.seam;
    ctx.lineWidth = 2;
    ctx.stroke();

    ctx.fillStyle = T.muted;
    ctx.font = "500 10.5px -apple-system, BlinkMacSystemFont, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "bottom";
    ctx.fillText("Cell 0 (loop seam)", cx, cy - seamOut - 3);

    // Clear clockwise movement direction arc inside ring
    const arrowR = radius - trackWidth / 2 - 15;
    if (arrowR > 28) {
      const aStart = -Math.PI / 2 + 0.20;
      const aEnd = -Math.PI / 2 + 0.88;
      ctx.beginPath();
      ctx.arc(cx, cy, arrowR, aStart, aEnd);
      ctx.strokeStyle = T.arrow;
      ctx.lineWidth = 1.5;
      ctx.stroke();

      const tipX = cx + arrowR * Math.cos(aEnd);
      const tipY = cy + arrowR * Math.sin(aEnd);
      const tanAngle = aEnd + Math.PI / 2;
      ctx.beginPath();
      ctx.moveTo(tipX, tipY);
      ctx.lineTo(tipX - 7 * Math.cos(tanAngle - 0.48), tipY - 7 * Math.sin(tanAngle - 0.48));
      ctx.lineTo(tipX - 7 * Math.cos(tanAngle + 0.48), tipY - 7 * Math.sin(tanAngle + 0.48));
      ctx.closePath();
      ctx.fillStyle = T.arrow;
      ctx.fill();
    }

    // Calm center readout
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = T.text;
    ctx.font = "600 17px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.fillText(`Step ${snap.step}`, cx, cy - 12);

    ctx.fillStyle = T.muted;
    ctx.font = "500 12px -apple-system, BlinkMacSystemFont, sans-serif";
    const roadMeters = Math.round(L * 7.5);
    ctx.fillText(`${L} cells (${roadMeters.toLocaleString()} m)`, cx, cy + 9);

    ctx.font = "500 10.5px -apple-system, BlinkMacSystemFont, sans-serif";
    if (positions.length === 0) {
      ctx.fillText("Empty road", cx, cy + 28);
      return;
    }
    ctx.fillText("Clockwise motion \u21BB", cx, cy + 28);

    // Scale vehicle markers cleanly with road length so dense rings remain readable
    const cellArc = (2 * Math.PI * radius) / L;
    const carLen = Math.max(2.6, Math.min(18, cellArc * 0.82));
    const carThick = Math.max(6, Math.min(14, trackWidth * 0.56));
    const slowSide = Math.max(4.5, Math.min(15, Math.max(carLen, carThick * 0.9)));

    for (let i = 0; i < positions.length; i++) {
      const cell = positions[i];
      const v = speeds[i];
      const isSlow = (classes[i] || 0) === 1;
      const isStopped = v === 0;
      const angle = -Math.PI / 2 + ((cell + 0.5) / L) * Math.PI * 2;
      const vx = cx + radius * Math.cos(angle);
      const vy = cy + radius * Math.sin(angle);

      ctx.save();
      ctx.translate(vx, vy);
      ctx.rotate(angle + Math.PI / 2);
      ctx.fillStyle = colorForSpeed(v, T);

      if (isSlow) {
        const w = Math.min(slowSide, Math.max(3.2, cellArc * 0.92));
        const h = Math.max(w, Math.min(15, trackWidth * 0.62));
        ctx.fillRect(-w / 2, -h / 2, w, h);
        ctx.strokeStyle = T.slowStroke;
        ctx.lineWidth = w >= 8 ? 1.8 : 1.1;
        ctx.strokeRect(-w / 2, -h / 2, w, h);
        ctx.restore();

        // Keep the "S" label upright at every clock angle around the ring
        if (w >= 10 && h >= 10) {
          ctx.save();
          ctx.fillStyle = "#ffffff";
          ctx.font = "700 8.5px -apple-system, BlinkMacSystemFont, sans-serif";
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText("S", vx, vy + 0.5);
          ctx.restore();
        }
        continue;
      } else {
        const halfL = carLen / 2;
        const halfT = carThick / 2;
        const r = Math.min(3.5, halfL * 0.7, halfT * 0.7);
        ctx.beginPath();
        if (typeof ctx.roundRect === "function") {
          ctx.roundRect(-halfL, -halfT, carLen, carThick, r);
        } else {
          ctx.rect(-halfL, -halfT, carLen, carThick);
        }
        ctx.fill();
        ctx.strokeStyle = isStopped ? T.stopRing : T.fastStroke;
        ctx.lineWidth = isStopped ? 1.3 : 0.8;
        ctx.stroke();
      }
      ctx.restore();
    }
  }

  /* ==================== Space-Time Diagram ==================== */
  function renderSpaceTimeDiagram(canvas, state, colorMode) {
    const { ctx, width, height } = prepareCanvas(canvas);
    ctx.clearRect(0, 0, width, height);

    if (!state || !state.space_time || state.space_time.length === 0) return;

    const T = getThemeTokens();
    const rows = state.space_time;
    const L = state.snapshot.road_length;

    const padLeft = 58;
    const padRight = 14;
    const padTop = 10;
    const padBottom = 38;

    const plotW = Math.max(1, width - padLeft - padRight);
    const plotH = Math.max(1, height - padTop - padBottom);

    ctx.fillStyle = T.plotBg;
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
          ctx.fillStyle = classGrid[c] === 1 ? T.classSlow : T.classFast;
        } else {
          ctx.fillStyle = colorForSpeed(speed, T);
        }
        ctx.fillRect(
          padLeft + c * cellW,
          y,
          Math.max(1.2, cellW - (cellW > 4 ? 0.5 : 0)),
          Math.max(1.2, rowH - (rowH > 3 ? 0.3 : 0))
        );
      }
    }

    // Plot border
    ctx.strokeStyle = T.axis;
    ctx.lineWidth = 1;
    ctx.strokeRect(padLeft, padTop, plotW, plotH);

    // X-axis ticks and label (Road Position)
    ctx.fillStyle = T.muted;
    ctx.font = "500 10px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.textBaseline = "top";
    ctx.textAlign = "left";
    ctx.fillText("0", padLeft, padTop + plotH + 5);
    ctx.textAlign = "center";
    ctx.fillText(`${Math.floor(L / 2)}`, padLeft + plotW / 2, padTop + plotH + 5);
    ctx.textAlign = "right";
    ctx.fillText(`${L - 1}`, padLeft + plotW, padTop + plotH + 5);

    ctx.fillStyle = T.text;
    ctx.font = "500 10.5px -apple-system, BlinkMacSystemFont, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText("Road Position (cell index, 0 \u2192 L\u22121)", padLeft + plotW / 2, padTop + plotH + 20);

    // Y-axis ticks and rotated label (Time)
    const firstStep = rows[0].step;
    const lastStep = rows[rows.length - 1].step;
    ctx.fillStyle = T.muted;
    ctx.font = "500 10px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.textAlign = "right";
    ctx.textBaseline = "top";
    ctx.fillText(`${firstStep}`, padLeft - 6, padTop);
    if (lastStep !== firstStep) {
      const lastY = Math.min(padTop + plotH, padTop + rows.length * rowH);
      ctx.textBaseline = "bottom";
      ctx.fillText(`${lastStep}`, padLeft - 6, Math.max(padTop + 14, lastY));
    }

    ctx.save();
    ctx.translate(14, padTop + plotH / 2);
    ctx.rotate(-Math.PI / 2);
    ctx.fillStyle = T.text;
    ctx.font = "500 10.5px -apple-system, BlinkMacSystemFont, sans-serif";
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("Time (step \u2193)", 0, 0);
    ctx.restore();

    if (state.snapshot.num_vehicles === 0) {
      ctx.fillStyle = T.muted;
      ctx.font = "500 12px -apple-system, BlinkMacSystemFont, sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText("Empty road (no vehicle trajectories)", padLeft + plotW / 2, padTop + plotH / 2);
    }
  }

  /* ==================== Scientific XY Plot Renderer ==================== */
  function drawMarker(ctx, shape, x, y, r, color) {
    ctx.fillStyle = color;
    ctx.beginPath();
    if (shape === "square") {
      ctx.rect(x - r, y - r, r * 2, r * 2);
    } else if (shape === "triangle") {
      ctx.moveTo(x, y - r * 1.15);
      ctx.lineTo(x + r * 1.1, y + r * 0.95);
      ctx.lineTo(x - r * 1.1, y + r * 0.95);
      ctx.closePath();
    } else if (shape === "inv-triangle") {
      ctx.moveTo(x, y + r * 1.15);
      ctx.lineTo(x + r * 1.1, y - r * 0.95);
      ctx.lineTo(x - r * 1.1, y - r * 0.95);
      ctx.closePath();
    } else if (shape === "diamond") {
      ctx.moveTo(x, y - r * 1.15);
      ctx.lineTo(x + r * 1.15, y);
      ctx.lineTo(x, y + r * 1.15);
      ctx.lineTo(x - r * 1.15, y);
      ctx.closePath();
    } else {
      ctx.arc(x, y, r, 0, Math.PI * 2);
    }
    ctx.fill();
  }

  function linearTicks(minVal, maxVal, count) {
    const span = maxVal - minVal;
    if (span <= 0) return [minVal];
    const roughStep = span / Math.max(1, count);
    const pow10 = Math.pow(10, Math.floor(Math.log10(roughStep)));
    const norm = roughStep / pow10;
    let niceStep;
    if (norm <= 1.5) niceStep = 1 * pow10;
    else if (norm <= 3) niceStep = 2 * pow10;
    else if (norm <= 7) niceStep = 5 * pow10;
    else niceStep = 10 * pow10;

    const start = Math.ceil((minVal - 1e-12) / niceStep) * niceStep;
    const ticks = [];
    for (let v = start; v <= maxVal + 1e-12; v += niceStep) {
      ticks.push(Math.abs(v) < 1e-12 ? 0 : Number(v.toPrecision(10)));
    }
    return ticks;
  }

  function logTicks(minVal, maxVal) {
    const minExp = Math.floor(Math.log10(minVal));
    const maxExp = Math.ceil(Math.log10(maxVal));
    const ticks = [];
    for (let e = minExp; e <= maxExp; e++) {
      const val = Math.pow(10, e);
      if (val >= minVal * 0.999 && val <= maxVal * 1.001) {
        ticks.push(val);
      }
    }
    if (ticks.length < 2) {
      ticks.push(minVal, maxVal);
    }
    return ticks;
  }

  function formatTickDefault(val, isLog) {
    if (isLog) {
      const exp = Math.round(Math.log10(val));
      if (Math.abs(val - Math.pow(10, exp)) / val < 1e-3) {
        if (exp >= 0 && exp <= 3) return String(Math.round(val));
        return `1e${exp}`;
      }
      return val < 0.01 ? val.toExponential(0) : String(Number(val.toPrecision(2)));
    }
    if (Math.abs(val) >= 100 || Math.abs(val - Math.round(val)) < 1e-9) {
      return String(Math.round(val));
    }
    if (Math.abs(val) < 0.01) return val.toFixed(3);
    return Number(val.toFixed(2)).toString();
  }

  /* Render a clean scientific 2D plot with series, error bars, guides, and legend. */
  function renderXYPlot(canvas, spec) {
    const { ctx, width, height } = prepareCanvas(canvas);
    ctx.clearRect(0, 0, width, height);

    const T = getThemeTokens();
    const xLog = spec.xScale === "log";
    const yLog = spec.yScale === "log";

    const padLeft = spec.padLeft != null ? spec.padLeft : 54;
    const padRight = spec.padRight != null ? spec.padRight : 14;
    const padTop = spec.padTop != null ? spec.padTop : 14;
    const padBottom = spec.padBottom != null ? spec.padBottom : 40;

    const plotW = Math.max(10, width - padLeft - padRight);
    const plotH = Math.max(10, height - padTop - padBottom);

    ctx.fillStyle = T.plotBg;
    ctx.fillRect(0, 0, width, height);

    const xMin = spec.xMin;
    const xMax = spec.xMax;
    const yMin = spec.yMin;
    const yMax = spec.yMax;

    const mapX = (x) => {
      if (xLog) {
        return padLeft + ((Math.log10(x) - Math.log10(xMin)) / (Math.log10(xMax) - Math.log10(xMin))) * plotW;
      }
      return padLeft + ((x - xMin) / (xMax - xMin)) * plotW;
    };

    const mapY = (y) => {
      if (yLog) {
        return padTop + plotH - ((Math.log10(y) - Math.log10(yMin)) / (Math.log10(yMax) - Math.log10(yMin))) * plotH;
      }
      return padTop + plotH - ((y - yMin) / (yMax - yMin)) * plotH;
    };

    const xTicks = spec.xTicks || (xLog ? logTicks(xMin, xMax) : linearTicks(xMin, xMax, 5));
    const yTicks = spec.yTicks || (yLog ? logTicks(yMin, yMax) : linearTicks(yMin, yMax, 4));

    // Grid lines
    ctx.strokeStyle = T.grid;
    ctx.lineWidth = 0.8;
    ctx.setLineDash([3, 3]);
    xTicks.forEach((xv) => {
      const px = mapX(xv);
      if (px < padLeft - 1 || px > padLeft + plotW + 1) return;
      ctx.beginPath();
      ctx.moveTo(px, padTop);
      ctx.lineTo(px, padTop + plotH);
      ctx.stroke();
    });
    yTicks.forEach((yv) => {
      const py = mapY(yv);
      if (py < padTop - 1 || py > padTop + plotH + 1) return;
      ctx.beginPath();
      ctx.moveTo(padLeft, py);
      ctx.lineTo(padLeft + plotW, py);
      ctx.stroke();
    });
    ctx.setLineDash([]);

    // Vertical reference guides
    (spec.vGuides || []).forEach((guide) => {
      const gx = mapX(guide.x);
      if (gx < padLeft || gx > padLeft + plotW) return;
      ctx.save();
      ctx.strokeStyle = T.seriesRef;
      ctx.lineWidth = 1.05;
      ctx.setLineDash([4, 3]);
      ctx.beginPath();
      ctx.moveTo(gx, padTop);
      ctx.lineTo(gx, padTop + plotH);
      ctx.stroke();
      ctx.setLineDash([]);
      if (guide.label) {
        ctx.fillStyle = T.muted;
        ctx.font = "500 9.5px -apple-system, BlinkMacSystemFont, sans-serif";
        ctx.textAlign = guide.align || "left";
        ctx.textBaseline = "top";
        const offset = guide.align === "right" ? -4 : 4;
        ctx.fillText(guide.label, gx + offset, padTop + (guide.yOffset || 4));
      }
      ctx.restore();
    });

    // Clip to plot area for data series
    ctx.save();
    ctx.beginPath();
    ctx.rect(padLeft - 2, padTop - 2, plotW + 4, plotH + 4);
    ctx.clip();

    (spec.series || []).forEach((s, sIdx) => {
      const color =
        s.color === "ref"
          ? T.seriesRef
          : s.colorIndex != null
          ? T.series[s.colorIndex % T.series.length]
          : T.series[sIdx % T.series.length];
      const marker = s.marker === false ? null : s.marker || MARKERS[sIdx % MARKERS.length];
      const pts = s.points || [];
      if (!pts.length) return;

      // Line
      if (!s.scatterOnly) {
        ctx.beginPath();
        ctx.strokeStyle = color;
        ctx.lineWidth = s.lineWidth || 1.7;
        if (s.dashed) ctx.setLineDash([5, 3]);
        let started = false;
        for (let i = 0; i < pts.length; i++) {
          const p = pts[i];
          if (p.x == null || p.y == null || !Number.isFinite(p.x) || !Number.isFinite(p.y)) {
            started = false;
            continue;
          }
          if ((xLog && p.x <= 0) || (yLog && p.y <= 0)) {
            started = false;
            continue;
          }
          const px = mapX(p.x);
          const py = mapY(p.y);
          if (!started) {
            ctx.moveTo(px, py);
            started = true;
          } else {
            ctx.lineTo(px, py);
          }
        }
        ctx.stroke();
        ctx.setLineDash([]);
      }

      // Error bars & markers
      const r = s.markerSize || 3.3;
      for (let i = 0; i < pts.length; i++) {
        const p = pts[i];
        if (p.x == null || p.y == null || !Number.isFinite(p.x) || !Number.isFinite(p.y)) continue;
        if ((xLog && p.x <= 0) || (yLog && p.y <= 0)) continue;
        const px = mapX(p.x);
        const py = mapY(p.y);

        if (p.yErr && p.yErr > 0 && !yLog) {
          const yTop = mapY(p.y + p.yErr);
          const yBot = mapY(p.y - p.yErr);
          ctx.strokeStyle = color;
          ctx.lineWidth = 1.1;
          ctx.beginPath();
          ctx.moveTo(px, yTop);
          ctx.lineTo(px, yBot);
          ctx.moveTo(px - 2.5, yTop);
          ctx.lineTo(px + 2.5, yTop);
          ctx.moveTo(px - 2.5, yBot);
          ctx.lineTo(px + 2.5, yBot);
          ctx.stroke();
        }

        if (marker) {
          drawMarker(ctx, marker, px, py, r, color);
        }
      }
    });
    ctx.restore();

    // Axes (left & bottom spines only)
    ctx.strokeStyle = T.axis;
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.moveTo(padLeft, padTop);
    ctx.lineTo(padLeft, padTop + plotH);
    ctx.lineTo(padLeft + plotW, padTop + plotH);
    ctx.stroke();

    // Tick labels
    const fmtX = spec.formatX || ((v) => formatTickDefault(v, xLog));
    const fmtY = spec.formatY || ((v) => formatTickDefault(v, yLog));

    ctx.fillStyle = T.muted;
    ctx.font = "500 9.5px ui-monospace, SFMono-Regular, Menlo, monospace";
    ctx.textAlign = "center";
    ctx.textBaseline = "top";
    xTicks.forEach((xv) => {
      const px = mapX(xv);
      if (px < padLeft - 2 || px > padLeft + plotW + 2) return;
      ctx.fillText(fmtX(xv), px, padTop + plotH + 5);
    });

    ctx.textAlign = "right";
    ctx.textBaseline = "middle";
    yTicks.forEach((yv) => {
      const py = mapY(yv);
      if (py < padTop - 2 || py > padTop + plotH + 2) return;
      ctx.fillText(fmtY(yv), padLeft - 6, py);
    });

    // Axis titles
    ctx.fillStyle = T.text;
    ctx.font = "500 10.5px -apple-system, BlinkMacSystemFont, sans-serif";
    if (spec.xLabel) {
      ctx.textAlign = "center";
      ctx.textBaseline = "bottom";
      ctx.fillText(spec.xLabel, padLeft + plotW / 2, height - 3);
    }
    if (spec.yLabel) {
      ctx.save();
      ctx.translate(13, padTop + plotH / 2);
      ctx.rotate(-Math.PI / 2);
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(spec.yLabel, 0, 0);
      ctx.restore();
    }

    // Compact legend box
    const legendItems = (spec.series || [])
      .map((s, sIdx) => ({
        label: s.label,
        dashed: Boolean(s.dashed),
        scatterOnly: Boolean(s.scatterOnly),
        marker: s.marker === false ? null : s.marker || MARKERS[sIdx % MARKERS.length],
        color:
          s.color === "ref"
            ? T.seriesRef
            : s.colorIndex != null
            ? T.series[s.colorIndex % T.series.length]
            : T.series[sIdx % T.series.length],
      }))
      .filter((item) => Boolean(item.label));

    if (legendItems.length > 0) {
      ctx.font = "500 9.5px -apple-system, BlinkMacSystemFont, sans-serif";
      const lineH = 14;
      const swatchW = 18;
      let maxTextW = 0;
      legendItems.forEach((item) => {
        maxTextW = Math.max(maxTextW, ctx.measureText(item.label).width);
      });
      const boxW = Math.min(plotW - 16, swatchW + maxTextW + 18);
      const boxH = legendItems.length * lineH + 10;

      const pos = spec.legendPos || "top-right";
      let bx = padLeft + plotW - boxW - 8;
      let by = padTop + 8;
      if (pos === "top-left") {
        bx = padLeft + 8;
        by = padTop + 8;
      } else if (pos === "bottom-left") {
        bx = padLeft + 8;
        by = padTop + plotH - boxH - 8;
      } else if (pos === "bottom-right") {
        bx = padLeft + plotW - boxW - 8;
        by = padTop + plotH - boxH - 8;
      } else if (pos === "center-right") {
        bx = padLeft + plotW - boxW - 8;
        by = padTop + (plotH - boxH) / 2;
      }

      ctx.save();
      ctx.globalAlpha = 0.92;
      ctx.fillStyle = T.surface;
      ctx.fillRect(bx, by, boxW, boxH);
      ctx.globalAlpha = 1;
      ctx.strokeStyle = T.border;
      ctx.lineWidth = 0.9;
      ctx.strokeRect(bx, by, boxW, boxH);

      legendItems.forEach((item, idx) => {
        const iy = by + 5 + idx * lineH + lineH / 2;
        const sx = bx + 7;

        if (!item.scatterOnly) {
          ctx.beginPath();
          ctx.strokeStyle = item.color;
          ctx.lineWidth = 1.6;
          if (item.dashed) ctx.setLineDash([4, 2.5]);
          ctx.moveTo(sx, iy);
          ctx.lineTo(sx + swatchW - 4, iy);
          ctx.stroke();
          ctx.setLineDash([]);
        }
        if (item.marker) {
          drawMarker(ctx, item.marker, sx + (swatchW - 4) / 2, iy, 2.7, item.color);
        }

        ctx.fillStyle = T.text;
        ctx.textAlign = "left";
        ctx.textBaseline = "middle";
        ctx.fillText(item.label, sx + swatchW + 2, iy + 0.5);
      });
      ctx.restore();
    }
  }

  return {
    getThemeTokens,
    renderCircularRing,
    renderSpaceTimeDiagram,
    renderXYPlot,
  };
})();
