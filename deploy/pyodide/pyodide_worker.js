/* Dedicated Web Worker running the unmodified Python traffic_sim engine in Pyodide.
 * Runs off the main UI thread so NumPy initialization and live verification never block rendering.
 */

"use strict";

const PYODIDE_INDEX_URL = "https://cdn.jsdelivr.net/pyodide/v0.29.3/full/";
const BUNDLE_URL = new URL("../../data/python_bundle.json", self.location.href).href;

let dispatchFn = null;
let initPromise = null;

function postStatus(stage, message) {
  self.postMessage({ type: "status", stage, message });
}

function ensureDir(fs, dirPath) {
  const parts = dirPath.split("/").filter(Boolean);
  let current = "";
  for (const part of parts) {
    current += "/" + part;
    try {
      fs.mkdir(current);
    } catch (_) {
      // Directory already exists.
    }
  }
}

async function initializeEngine() {
  if (dispatchFn) return dispatchFn;

  postStatus("runtime", "Loading Python runtime (Pyodide)...");
  importScripts(PYODIDE_INDEX_URL + "pyodide.js");

  const [pyodide, bundleResp] = await Promise.all([
    loadPyodide({ indexURL: PYODIDE_INDEX_URL }),
    fetch(BUNDLE_URL, { cache: "no-cache" }),
  ]);

  if (!bundleResp.ok) {
    throw new Error(`Failed to load Python engine bundle (HTTP ${bundleResp.status}).`);
  }
  const bundleFiles = await bundleResp.json();

  postStatus("numpy", "Loading NumPy scientific engine...");
  await pyodide.loadPackage("numpy");

  postStatus("engine", "Initializing Nagel-Schreckenberg simulation...");
  const fs = pyodide.FS;
  ensureDir(fs, "/app");

  for (const [relPath, sourceText] of Object.entries(bundleFiles)) {
    const fullPath = "/app/" + relPath;
    const slashIdx = fullPath.lastIndexOf("/");
    if (slashIdx > 0) {
      ensureDir(fs, fullPath.slice(0, slashIdx));
    }
    fs.writeFile(fullPath, sourceText, { encoding: "utf8" });
  }

  pyodide.runPython("import sys\nif '/app' not in sys.path:\n    sys.path.insert(0, '/app')\n");
  const bridgeModule = pyodide.pyimport("engine_bridge");
  dispatchFn = bridgeModule.dispatch;

  postStatus("ready", "Python simulation engine ready.");
  return dispatchFn;
}

function ensureInitialized() {
  if (!initPromise) {
    initPromise = initializeEngine().catch((err) => {
      initPromise = null;
      throw err;
    });
  }
  return initPromise;
}

// Start warming up Pyodide + NumPy immediately when worker spawns.
ensureInitialized().catch((err) => {
  postStatus("error", err && err.message ? err.message : String(err));
});

self.onmessage = async (event) => {
  const msg = event.data;
  if (!msg || msg.type !== "call") return;

  const { id, action, payload } = msg;
  try {
    const dispatch = await ensureInitialized();
    const rawJson = dispatch(action, JSON.stringify(payload === undefined ? {} : payload));
    self.postMessage({ type: "response", id, rawJson });
  } catch (err) {
    const message = err && err.message ? err.message : String(err);
    self.postMessage({
      type: "response",
      id,
      rawJson: JSON.stringify({
        ok: false,
        status: 500,
        data: { error: message },
      }),
    });
  }
};
