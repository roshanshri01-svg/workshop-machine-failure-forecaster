/* Main Dashboard Page Controller — Zero Mock Data */
(function () {
  "use strict";

  const UI = window.WMFF_UI;
  const API = window.WMFF_API;
  const C = window.WMFF_CONFIG.palette;

  function renderOffline() {
    document.getElementById("kpi-snapshots").textContent = "—";
    document.getElementById("kpi-channels").textContent = "—";
    document.getElementById("kpi-bearings").textContent = "—";
    document.getElementById("kpi-alerts").textContent = "—";

    document.getElementById("dashboard-chart-wrap").innerHTML = UI.renderEmptyState(
      "Live degradation trends awaiting Stage 7 API",
      "No placeholder chart data is rendered. Start the Flask REST API (Stage 7) to plot authentic NASA IMS RMS trajectories from SQLite/PostgreSQL."
    );
    document.getElementById("dashboard-alerts-body").innerHTML = UI.renderEmptyState(
      "Model alerts unavailable offline",
      "Confirmed failures and same-shaft sibling vibration alerts will populate from /api/predictions once the backend is connected."
    );
    document.getElementById("dashboard-machines-body").innerHTML =
      '<tr><td colspan="7">' +
      UI.renderEmptyState(
        "Bearing records awaiting backend connection",
        "Connect /api/machines to inspect all 12 NASA IMS bearing positions, RMS summaries, failure labels, and latest out-of-fold risk scores."
      ) +
      "</td></tr>";
  }

  function renderChart(series) {
    const wrap = document.getElementById("dashboard-chart-wrap");
    if (!window.Chart || !series || !series.length) {
      wrap.innerHTML = UI.renderEmptyState("No trend points available", "Select a dataset run once live records are returned by the API.");
      return;
    }
    wrap.innerHTML = '<div class="chart-box"><canvas id="dashboard-rms-chart" aria-label="RMS degradation trend"></canvas></div>';
    const ctx = document.getElementById("dashboard-rms-chart").getContext("2d");
    const colors = [C.red, C.blue, C.green, C.amber];
    new window.Chart(ctx, {
      type: "line",
      data: {
        datasets: series.map((s, idx) => ({
          label: s.label,
          data: s.points,
          borderColor: colors[idx % colors.length],
          borderWidth: s.failure_documented ? 2 : 1.25,
          pointRadius: 0,
          tension: 0.1,
        })),
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        parsing: { xAxisKey: "x", yAxisKey: "y" },
        scales: {
          x: { type: "linear", title: { display: true, text: "Active Runtime Hours" }, grid: { color: "#E2E8F0" } },
          y: { title: { display: true, text: "RMS Acceleration (g)" }, grid: { color: "#E2E8F0" } },
        },
        plugins: { legend: { position: "bottom" } },
      },
    });
  }

  async function init() {
    UI.initShell("dashboard", "Main Dashboard");
    const [ov, predRes, trends] = await Promise.all([
      API.analyticsOverview(),
      API.listPredictions(),
      API.analyticsTrends({ metric: "rms" }),
    ]);

    if (!ov.ok) {
      renderOffline();
      return;
    }

    const d = ov.data;
    document.getElementById("kpi-snapshots").textContent = Number(d.raw_snapshots || 0).toLocaleString();
    document.getElementById("kpi-channels").textContent = Number(d.sensor_measurements || 0).toLocaleString();
    document.getElementById("kpi-bearings").textContent = Number(d.machines || 0).toLocaleString();
    document.getElementById("kpi-alerts").textContent = Number(d.high_or_critical_alerts || 0).toLocaleString();

    if (trends.ok && trends.data && trends.data.series) {
      renderChart(trends.data.series);
    }

    if (predRes.ok && Array.isArray(predRes.data) && predRes.data.length) {
      const confirmed = predRes.data.filter((p) => p.failure_documented);
      const siblingAlerts = predRes.data.filter((p) => !p.failure_documented && (p.risk_level === "high" || p.risk_level === "critical"));
      document.getElementById("dashboard-alerts-body").innerHTML =
        '<div style="display:flex;flex-direction:column;gap:12px;">' +
        '<div><span class="badge badge-critical">Confirmed Failures (' + confirmed.length + ")</span> " +
        UI.escapeHtml(confirmed.map((c) => c.machine_code).join(", ") || "None") + "</div>" +
        '<div><span class="badge badge-warn">Sibling Vibration Alerts (' + siblingAlerts.length + ")</span> " +
        UI.escapeHtml(siblingAlerts.map((s) => s.machine_code).join(", ") || "None") +
        '<p class="panel-meta" style="margin-top:4px;">Note: Same-shaft vibration coupling can elevate alerts on adjacent non-failed bearings.</p></div>' +
        "</div>";

      document.getElementById("dashboard-machines-body").innerHTML = predRes.data
        .map(
          (row) =>
            "<tr>" +
            '<td class="mono"><strong>' + UI.escapeHtml(row.machine_code) + "</strong></td>" +
            "<td>" + UI.escapeHtml(row.run_code || "—") + "</td>" +
            "<td>" + (row.failure_documented ? '<span class="badge badge-critical">Documented: ' + UI.escapeHtml(row.damage_type || "Failed") + "</span>" : '<span class="badge badge-neutral">No failure documented</span>') + "</td>" +
            "<td>" + UI.riskBadge(row.risk_level) + "</td>" +
            '<td class="num text-right">' + UI.renderValueOrUnavailable(row.risk_score !== null ? Number(row.risk_score).toFixed(4) : null) + "</td>" +
            '<td class="num text-right">' + (row.failure_documented ? UI.renderValueOrUnavailable(row.predicted_rul_hours, "h*") : '<span class="badge badge-neutral">Not validated</span>') + "</td>" +
            '<td class="mono" style="font-size:12px;">' + UI.escapeHtml(row.measured_at || "—") + "</td>" +
            "</tr>"
        )
        .join("");
    }
  }

  document.addEventListener("DOMContentLoaded", init);
})();
