/* AI Prediction Page Controller — Zero Mock Data */
(function () {
  "use strict";

  const UI = window.WMFF_UI;
  const API = window.WMFF_API;
  const C = window.WMFF_CONFIG.palette;
  let contribChart = null;

  function showOfflineResult(message) {
    document.getElementById("prediction-output").innerHTML = UI.renderEmptyState(
      "Prediction endpoint unavailable",
      message
    );
    document.getElementById("contrib-chart-wrap").innerHTML = UI.renderEmptyState(
      "No feature contributions to display",
      "Run a supported prediction via /api/predictions/run (Stage 7) to view top contributing features."
    );
  }

  function renderContributions(items) {
    const wrap = document.getElementById("contrib-chart-wrap");
    if (!window.Chart || !items || !items.length) {
      wrap.innerHTML = UI.renderEmptyState("No contributing feature payload", "Explanation features are returned strictly by real model inference.");
      return;
    }
    wrap.innerHTML = '<div class="chart-box"><canvas id="contrib-chart" aria-label="Top contributing features"></canvas></div>';
    if (contribChart) contribChart.destroy();
    contribChart = new window.Chart(document.getElementById("contrib-chart").getContext("2d"), {
      type: "bar",
      data: {
        labels: items.map((i) => i.feature),
        datasets: [
          {
            label: "Contribution Score (|Robust Z| × Importance)",
            data: items.map((i) => i.contribution_score),
            backgroundColor: C.blue,
          },
        ],
      },
      options: {
        indexAxis: "y",
        responsive: true,
        maintainAspectRatio: false,
        scales: { x: { beginAtZero: true, grid: { color: "#E2E8F0" } } },
        plugins: { legend: { position: "bottom" } },
      },
    });
  }

  async function init() {
    UI.initShell("predict", "AI Prediction");
    const machineSel = document.getElementById("pred-machine");
    const form = document.getElementById("prediction-form");

    const mRes = await API.listMachines();
    if (mRes.ok && Array.isArray(mRes.data)) {
      machineSel.innerHTML =
        '<option value="">Select a bearing run…</option>' +
        mRes.data
          .map((m) => '<option value="' + UI.escapeHtml(m.id) + '">' + UI.escapeHtml(m.machine_code + " (" + m.run_code + ")") + "</option>")
          .join("");
    }

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const machineId = machineSel.value;
      const modelTag = document.getElementById("pred-model").value;
      if (!machineId) {
        document.getElementById("prediction-output").innerHTML =
          '<div class="callout callout-warn">Please select a verified machine run once the Stage 7 API is connected.</div>';
        return;
      }

      const res = await API.runPrediction({ machine_id: Number(machineId), model_version: modelTag });
      if (!res.ok) {
        showOfflineResult(res.error);
        return;
      }

      const p = res.data;
      const metricLine =
        p.task_type === "anomaly_detection"
          ? '<div class="kv-item"><dt>Anomaly Score (NOT Probability)</dt><dd class="num">' + UI.renderValueOrUnavailable(p.anomaly_score) + "</dd></div>"
          : p.task_type === "rul_estimation"
          ? '<div class="kv-item"><dt>Estimated RUL (Indicative)</dt><dd class="num">' + (p.rul_validated ? UI.renderValueOrUnavailable(p.predicted_rul_hours, "h*") : '<span class="badge badge-neutral">Unvalidated / High uncertainty</span>') + "</dd></div>"
          : '<div class="kv-item"><dt>Failure Risk Score</dt><dd class="num">' + UI.renderValueOrUnavailable(p.risk_score !== null ? p.risk_score : (p.is_anomaly ? "Rule Flagged" : "Normal")) + "</dd></div>";

      document.getElementById("prediction-output").innerHTML =
        '<dl class="kv-list">' +
        '<div class="kv-item"><dt>Bearing</dt><dd class="mono">' + UI.escapeHtml(p.machine_code) + " (" + (p.failure_documented ? "Doc. Failed" : "No Failure Doc.") + ")</dd></div>" +
        '<div class="kv-item"><dt>Alert Level</dt><dd>' + UI.riskBadge(p.risk_level) + "</dd></div>" +
        metricLine +
        '<div class="kv-item"><dt>Task Type</dt><dd>' + UI.escapeHtml(p.task_type) + "</dd></div>" +
        '<div class="kv-item"><dt>Model Version</dt><dd class="mono">' + UI.escapeHtml(p.model_version) + "</dd></div>" +
        '<div class="kv-item"><dt>Source Snapshot</dt><dd class="mono" style="font-size:12px;">' + UI.escapeHtml(p.source_member_path || "—") + "</dd></div>" +
        '<div class="kv-item"><dt>Observed At</dt><dd class="mono" style="font-size:12px;">' + UI.escapeHtml(p.measured_at || "—") + "</dd></div>" +
        '<div class="kv-item"><dt>Snapshot SHA-256</dt><dd class="mono" style="font-size:11px;">' + UI.escapeHtml((p.source_file_sha256 || "—").slice(0, 16)) + "…</dd></div>" +
        "</dl>" +
        '<div class="callout callout-warn" style="margin-top:16px;"><strong>Limitations:</strong> ' + UI.escapeHtml(p.limitation_note || window.WMFF_CONFIG.stage5Limits) + "</div>";

      renderContributions((p.explanation && p.explanation.top_contributing_features) || []);
    });
  }

  document.addEventListener("DOMContentLoaded", init);
})();
