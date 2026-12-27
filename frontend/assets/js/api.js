/* Workshop Machine Failure Forecaster — REST API Client (Stage 7 Ready)
 *
 * ZERO mock, dummy, or fallback synthetic data is returned on failure.
 * When the Flask REST API is unreachable (Stage 6 standalone preview),
 * callers receive structured { ok: false, error, offline: true } responses
 * and render explicit empty/unavailable states.
 */
(function () {
  "use strict";

  const cfg = window.WMFF_CONFIG;

  async function request(path, options) {
    const controller = new AbortController();
    const timer = window.setTimeout(() => controller.abort(), cfg.requestTimeoutMs);
    const url = cfg.apiBaseUrl + path;
    try {
      const resp = await fetch(url, Object.assign({ signal: controller.signal }, options || {}));
      const contentType = resp.headers.get("content-type") || "";
      const payload = contentType.includes("application/json") ? await resp.json() : await resp.text();
      if (!resp.ok) {
        const msg =
          payload && typeof payload === "object" && payload.error
            ? String(payload.error)
            : "HTTP " + resp.status;
        return { ok: false, status: resp.status, offline: false, error: msg, data: null };
      }
      return { ok: true, status: resp.status, offline: false, error: null, data: payload };
    } catch (err) {
      const isTimeout = err && err.name === "AbortError";
      return {
        ok: false,
        status: 0,
        offline: true,
        error: isTimeout
          ? "Backend API request timed out."
          : "Backend REST API is not connected yet (planned for Stage 7).",
        data: null,
      };
    } finally {
      window.clearTimeout(timer);
    }
  }

  function qs(params) {
    const entries = Object.entries(params || {}).filter(([, v]) => v !== undefined && v !== null && v !== "");
    return entries.length ? "?" + new URLSearchParams(entries).toString() : "";
  }

  window.WMFF_API = Object.freeze({
    health: () => request("/health"),
    listDatasets: () => request("/datasets"),
    getDataset: (id) => request("/datasets/" + encodeURIComponent(id)),
    listMeasurements: (params) => request("/measurements" + qs(params)),
    listMachines: (params) => request("/machines" + qs(params)),
    getMeasurements: (machineId, params) => request("/machines/" + encodeURIComponent(machineId) + "/measurements" + qs(params)),
    getFeatures: (machineId, params) => request("/machines/" + encodeURIComponent(machineId) + "/features" + qs(params)),
    uploadCsv: (formData) => request("/datasets/upload", { method: "POST", body: formData }),
    runPrediction: (body) =>
      request("/predictions/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    listPredictions: (params) => request("/predictions" + qs(params)),
    analyticsOverview: () => request("/analytics/overview"),
    analyticsModels: () => request("/analytics/models"),
    analyticsTrends: (params) => request("/analytics/trends" + qs(params)),
    planInspections: (body) =>
      request("/inspections/plan", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      }),
    exportReportUrl: (params) => cfg.apiBaseUrl + "/reports/export" + qs(params),
  });
})();
