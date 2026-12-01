/* Thin HTTP API client for the local offline Flask backend.
 * Contains zero simulation mathematics; all computations occur in Python.
 */

window.TrafficAPI = (function () {
  "use strict";

  async function requestJson(url, options) {
    const resp = await fetch(url, options);
    const text = await resp.text();
    let data = null;
    try {
      data = text ? JSON.parse(text) : {};
    } catch (_) {
      throw new Error(`Unexpected non-JSON response (HTTP ${resp.status}).`);
    }
    if (!resp.ok) {
      const err = new Error(data.error || `Request failed (HTTP ${resp.status}).`);
      err.status = resp.status;
      err.code = data.code || null;
      err.payload = data;
      throw err;
    }
    return data;
  }

  return {
    getHealth() {
      return requestJson("/api/health", { method: "GET" });
    },

    getPresets() {
      return requestJson("/api/presets", { method: "GET" });
    },

    getSimState() {
      return requestJson("/api/sim/state", { method: "GET" });
    },

    initSimulation(payload, signal) {
      return requestJson("/api/sim/init", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
        signal,
      });
    },

    resetSimulation(signal) {
      return requestJson("/api/sim/reset", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
        signal,
      });
    },

    stepSimulation(count, revision, signal) {
      return requestJson("/api/sim/step", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ count, revision }),
        signal,
      });
    },

    startExperiment(payload) {
      return requestJson("/api/experiments/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
    },

    getExperimentJob(jobId) {
      return requestJson(`/api/experiments/${encodeURIComponent(jobId)}`, {
        method: "GET",
      });
    },

    cancelExperimentJob(jobId) {
      return requestJson(`/api/experiments/${encodeURIComponent(jobId)}/cancel`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}",
      });
    },

    runVerification(payload) {
      return requestJson("/api/verification/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
    },
  };
})();
