/* Analytics Page Controller — Zero Mock Data */
(function () {
  "use strict";

  const UI = window.WMFF_UI;
  const API = window.WMFF_API;
  const C = window.WMFF_CONFIG.palette;

  function renderOffline() {
    document.getElementById("analytics-trend-wrap").innerHTML = UI.renderEmptyState(
      "Vibration trend chart awaiting Stage 7 API",
      "Connect /api/analytics/trends to plot real RMS, kurtosis, and spectral-energy trajectories from NASA IMS."
    );
    document.getElementById("analytics-model-chart-wrap").innerHTML = UI.renderEmptyState(
      "Model comparison chart awaiting Stage 7 API",
      "Connect /api/analytics/models to visualize pooled LOTRO precision, recall, and F1 scores from SQLite experiments."
    );
    document.getElementById("analytics-experiments-body").innerHTML =
      '<tr><td colspan="8">' +
      UI.renderEmptyState(
        "Evaluation metrics awaiting backend connection",
        "All 16 LOTRO experiment records reside in SQLite and will load via /api/analytics/models in Stage 7."
      ) +
      "</td></tr>";
    document.getElementById("analytics-cm-wrap").innerHTML = UI.renderEmptyState(
      "Confusion matrix unavailable offline",
      "No placeholder counts are shown."
    );
  }

  function renderModelComparison(overallRows) {
    const wrap = document.getElementById("analytics-model-chart-wrap");
    const clsRows = overallRows.filter((r) => r.precision !== null);
    if (!window.Chart || !clsRows.length) {
      wrap.innerHTML = UI.renderEmptyState("No classification metrics returned", "Connect backend experiments table.");
      return;
    }
    wrap.innerHTML = '<div class="chart-box"><canvas id="model-comp-chart" aria-label="Model comparison metrics"></canvas></div>';
    new window.Chart(document.getElementById("model-comp-chart").getContext("2d"), {
      type: "bar",
      data: {
        labels: clsRows.map((r) => r.model_version),
        datasets: [
          { label: "Precision", data: clsRows.map((r) => r.precision), backgroundColor: C.blue },
          { label: "Recall", data: clsRows.map((r) => r.recall), backgroundColor: C.amber },
          { label: "F1-Score", data: clsRows.map((r) => r.f1_score), backgroundColor: C.green },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: { y: { beginAtZero: true, max: 1, grid: { color: "#E2E8F0" } } },
        plugins: { legend: { position: "bottom" } },
      },
    });
  }

  async function init() {
    UI.initShell("analytics", "Analytics");
    const [res, trendsRes] = await Promise.all([
      API.analyticsModels(),
      API.analyticsTrends({ run_code: "IMS_SET_3", metric: "rms" }),
    ]);
    if (!res.ok || !Array.isArray(res.data)) {
      renderOffline();
      return;
    }

    if (trendsRes.ok && trendsRes.data && trendsRes.data.series && window.Chart) {
      const tw = document.getElementById("analytics-trend-wrap");
      tw.innerHTML = '<div class="chart-box tall"><canvas id="analytics-rms-chart" aria-label="IMS_SET_3 RMS vibration trend"></canvas></div>';
      const colors = [C.steel, C.blue, C.red, C.amber];
      new window.Chart(document.getElementById("analytics-rms-chart").getContext("2d"), {
        type: "line",
        data: {
          datasets: trendsRes.data.series.map((s, idx) => ({
            label: s.label,
            data: s.points,
            borderColor: colors[idx % colors.length],
            borderWidth: s.failure_documented ? 2 : 1.15,
            pointRadius: 0,
            tension: 0.1,
          })),
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          parsing: { xAxisKey: "x", yAxisKey: "y" },
          scales: {
            x: { type: "linear", title: { display: true, text: "Active Runtime Hours (IMS_SET_3)" }, grid: { color: "#E2E8F0" } },
            y: { title: { display: true, text: "RMS Acceleration (" + trendsRes.data.unit + ")" }, grid: { color: "#E2E8F0" } },
          },
          plugins: { legend: { position: "bottom" } },
        },
      });
    }

    const rows = res.data;
    const overall = rows.filter((r) => String(r.experiment_name || "").endsWith("_lotro_overall"));
    renderModelComparison(overall);

    document.getElementById("analytics-experiments-body").innerHTML = rows
      .map(
        (r) =>
          "<tr>" +
          '<td class="mono">' + UI.escapeHtml(r.experiment_name) + "</td>" +
          '<td class="num text-right">' + UI.renderValueOrUnavailable(r.precision) + "</td>" +
          '<td class="num text-right">' + UI.renderValueOrUnavailable(r.recall) + "</td>" +
          '<td class="num text-right">' + UI.renderValueOrUnavailable(r.f1_score) + "</td>" +
          '<td class="num text-right">' + UI.renderValueOrUnavailable(r.false_alarms_per_day) + "</td>" +
          '<td class="num text-right">' + UI.renderValueOrUnavailable(r.prediction_lead_time_hours, "h") + "</td>" +
          '<td class="num text-right">' + UI.renderValueOrUnavailable(r.rul_mae_hours, "h") + "</td>" +
          '<td class="num text-right">' + UI.renderValueOrUnavailable(r.rul_rmse_hours, "h") + "</td>" +
          "</tr>"
      )
      .join("");

    const rfRow = overall.find((r) => r.model_version === "random_forest_cls_v1" && r.confusion_matrix);
    if (rfRow) {
      const [[tn, fp], [fn, tp]] = rfRow.confusion_matrix;
      document.getElementById("analytics-cm-wrap").innerHTML =
        '<div class="cm-grid">' +
        "<div></div>" +
        '<div class="cm-hdr">Pred Normal</div>' +
        '<div class="cm-hdr">Pred Degraded</div>' +
        '<div class="cm-hdr">True Normal</div>' +
        '<div class="cm-cell"><strong>' + Number(tn).toLocaleString() + "</strong>TN</div>" +
        '<div class="cm-cell"><strong>' + Number(fp).toLocaleString() + "</strong>FP</div>" +
        '<div class="cm-hdr">True Degraded</div>' +
        '<div class="cm-cell"><strong>' + Number(fn).toLocaleString() + "</strong>FN</div>" +
        '<div class="cm-cell"><strong>' + Number(tp).toLocaleString() + "</strong>TP</div>" +
        "</div>";
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
