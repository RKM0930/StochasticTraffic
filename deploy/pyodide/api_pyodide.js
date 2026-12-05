/* Browser-side Pyodide adapter implementing the exact window.TrafficAPI contract.
 * All simulation mathematics still execute strictly inside the unmodified Python
 * traffic_sim + NumPy engine (running in an isolated Web Worker per browser tab).
 */

window.TrafficAPI = (function () {
  "use strict";

  const WORKER_URL = "./static/js/pyodide_worker.js";
  const RESEARCH_DATA_URL = "./data/research_results.json";

  let worker = null;
  let nextCallId = 1;
  let engineReady = false;
  let engineStatusText = "Loading Python + NumPy simulation engine...";
  let engineFailed = false;
  let researchCachePromise = null;
  const pending = new Map();

  function createAbortError() {
    if (typeof DOMException === "function") {
      return new DOMException("The operation was aborted.", "AbortError");
    }
    const err = new Error("The operation was aborted.");
    err.name = "AbortError";
    return err;
  }

  /* ==================== Subtle Theme-Aware Loading Overlay ==================== */
  function injectOverlayStyles() {
    if (document.getElementById("pyodide-overlay-styles")) return;
    const style = document.createElement("style");
    style.id = "pyodide-overlay-styles";
    style.textContent = [
      ".ring-canvas-frame { position: relative; }",
      ".pyodide-overlay {",
      "  position: absolute;",
      "  inset: 0;",
      "  display: flex;",
      "  flex-direction: column;",
      "  align-items: center;",
      "  justify-content: center;",
      "  gap: 10px;",
      "  padding: 20px;",
      "  text-align: center;",
      "  background: var(--surface);",
      "  color: var(--ink);",
      "  border-radius: var(--radius);",
      "  z-index: 5;",
      "  transition: opacity 0.2s ease;",
      "}",
      ".pyodide-overlay.is-done {",
      "  opacity: 0;",
      "  pointer-events: none;",
      "}",
      ".pyodide-spinner {",
      "  width: 28px;",
      "  height: 28px;",
      "  border: 2.5px solid var(--border-strong);",
      "  border-top-color: var(--accent);",
      "  border-radius: 50%;",
      "  animation: pyodide-spin 0.8s linear infinite;",
      "}",
      "@keyframes pyodide-spin { to { transform: rotate(360deg); } }",
      "@media (prefers-reduced-motion: reduce) { .pyodide-spinner { animation: none; } }",
      ".pyodide-overlay-title {",
      "  font-size: 0.92rem;",
      "  font-weight: 600;",
      "  color: var(--ink);",
      "}",
      ".pyodide-overlay-sub {",
      "  font-size: 0.79rem;",
      "  color: var(--ink-muted);",
      "  max-width: 320px;",
      "}",
    ].join("\n");
    document.head.appendChild(style);
  }

  function ensureOverlay() {
    const frame = document.querySelector(".ring-canvas-frame");
    if (!frame) return null;
    injectOverlayStyles();
    let overlay = document.getElementById("pyodide-loading-overlay");
    if (!overlay) {
      overlay = document.createElement("div");
      overlay.id = "pyodide-loading-overlay";
      overlay.className = "pyodide-overlay";
      overlay.setAttribute("role", "status");
      overlay.setAttribute("aria-live", "polite");
      overlay.innerHTML =
        '<div class="pyodide-spinner" aria-hidden="true"></div>' +
        '<div class="pyodide-overlay-title">Starting Python Simulation Engine</div>' +
        '<div id="pyodide-overlay-msg" class="pyodide-overlay-sub"></div>';
      frame.appendChild(overlay);
    }
    return overlay;
  }

  function updateOverlay() {
    if (engineReady) {
      const existing = document.getElementById("pyodide-loading-overlay");
      if (existing) {
        existing.classList.add("is-done");
        window.setTimeout(() => {
          if (existing.parentNode) existing.parentNode.removeChild(existing);
        }, 250);
      }
      return;
    }

    const overlay = ensureOverlay();
    if (!overlay) return;
    const msgEl = document.getElementById("pyodide-overlay-msg");
    if (msgEl) {
      msgEl.textContent = engineStatusText;
    }
    if (engineFailed) {
      overlay.classList.add("is-done");
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", updateOverlay);
  } else {
    updateOverlay();
  }

  /* ==================== Worker Lifecycle & RPC ==================== */
  function getWorker() {
    if (worker) return worker;
    worker = new Worker(WORKER_URL);
    worker.onmessage = (event) => {
      const msg = event.data;
      if (!msg) return;

      if (msg.type === "status") {
        engineStatusText = msg.message || engineStatusText;
        if (msg.stage === "ready") {
          engineReady = true;
          engineFailed = false;
        } else if (msg.stage === "error") {
          engineFailed = true;
        }
        updateOverlay();
        return;
      }

      if (msg.type === "response") {
        const entry = pending.get(msg.id);
        if (!entry) return;
        pending.delete(msg.id);
        entry.cleanup();

        let envelope;
        try {
          envelope = JSON.parse(msg.rawJson);
        } catch (_) {
          entry.reject(new Error("Unexpected non-JSON response from Python worker."));
          return;
        }

        if (!envelope.ok) {
          const data = envelope.data || {};
          const err = new Error(data.error || `Request failed (HTTP ${envelope.status}).`);
          err.status = envelope.status || 500;
          err.code = data.code || null;
          err.payload = data;
          entry.reject(err);
          return;
        }

        if (!engineReady) {
          engineReady = true;
          engineFailed = false;
          updateOverlay();
        }
        entry.resolve(envelope.data);
      }
    };

    worker.onerror = (evt) => {
      const message =
        (evt && evt.message) || "Failed to initialize Python WebAssembly worker.";
      engineFailed = true;
      engineStatusText = message;
      updateOverlay();

      for (const [id, entry] of pending.entries()) {
        pending.delete(id);
        entry.cleanup();
        entry.reject(new Error(message));
      }
      worker = null;
    };

    return worker;
  }

  // Spawn worker immediately to overlap Pyodide download with initial page render.
  try {
    getWorker();
  } catch (_) {
    // Will surface cleanly when first API method is awaited.
  }

  function callWorker(action, payload, signal) {
    if (signal && signal.aborted) {
      return Promise.reject(createAbortError());
    }

    return new Promise((resolve, reject) => {
      const id = nextCallId++;
      let onAbort = null;

      const cleanup = () => {
        if (signal && onAbort) {
          signal.removeEventListener("abort", onAbort);
        }
      };

      if (signal) {
        onAbort = () => {
          if (pending.has(id)) {
            pending.delete(id);
            cleanup();
            reject(createAbortError());
          }
        };
        signal.addEventListener("abort", onAbort, { once: true });
      }

      pending.set(id, { resolve, reject, cleanup });
      try {
        getWorker().postMessage({ type: "call", id, action, payload });
      } catch (err) {
        pending.delete(id);
        cleanup();
        reject(err);
      }
    });
  }

  async function fetchResearchResults() {
    if (!researchCachePromise) {
      researchCachePromise = fetch(RESEARCH_DATA_URL)
        .then(async (resp) => {
          const text = await resp.text();
          let data = null;
          try {
            data = text ? JSON.parse(text) : {};
          } catch (_) {
            throw new Error(`Unexpected non-JSON research dataset (HTTP ${resp.status}).`);
          }
          if (!resp.ok) {
            throw new Error(data.error || `Failed to load research dataset (HTTP ${resp.status}).`);
          }
          return data;
        })
        .catch((err) => {
          researchCachePromise = null;
          throw err;
        });
    }
    return researchCachePromise;
  }

  return {
    getSimState() {
      return callWorker("get_state", {});
    },

    initSimulation(payload, signal) {
      return callWorker("init", payload, signal);
    },

    resetSimulation(signal) {
      return callWorker("reset", {}, signal);
    },

    stepSimulation(count, revision, signal) {
      return callWorker("step", { count, revision }, signal);
    },

    getResearchResults() {
      return fetchResearchResults();
    },

    runVerification(payload) {
      return callWorker("run_verification", payload || {});
    },
  };
})();
