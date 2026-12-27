/* Smart Inspection Planner Controller — Zero Fabricated Maintenance Records */
(function () {
  "use strict";

  const UI = window.WMFF_UI;
  const API = window.WMFF_API;

  async function init() {
    UI.initShell("inspections", "Smart Inspection Planner");
    const form = document.getElementById("planner-form");
    const tbody = document.getElementById("planner-queue-body");
    const statusBox = document.getElementById("planner-status");

    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const technicians = Number(document.getElementById("plan-techs").value);
      const durationMin = Number(document.getElementById("plan-duration").value);
      const shiftHours = Number(document.getElementById("plan-shift").value);

      if (!Number.isFinite(technicians) || technicians < 1 || !Number.isFinite(durationMin) || durationMin < 10 || !Number.isFinite(shiftHours) || shiftHours < 1) {
        statusBox.innerHTML = '<div class="callout callout-critical">Enter valid positive numbers (≥1 technician, ≥10 min inspection, ≥1 hour shift).</div>';
        return;
      }

      statusBox.innerHTML =
        '<div class="callout callout-info">Submitting <strong>user-entered scheduling assumptions</strong> (' +
        UI.escapeHtml(technicians) + " tech(s), " +
        UI.escapeHtml(durationMin) + " min/inspection, " +
        UI.escapeHtml(shiftHours) + " h shift) to /api/inspections/plan…</div>";

      const res = await API.planInspections({
        technician_count: technicians,
        inspection_duration_minutes: durationMin,
        shift_hours: shiftHours,
        is_user_assumption: true,
      });

      if (!res.ok) {
        statusBox.innerHTML = '<div class="callout callout-warn">' + UI.escapeHtml(res.error) + "</div>";
        tbody.innerHTML =
          '<tr><td colspan="6">' +
          UI.renderEmptyState(
            "Inspection queue awaiting Stage 7 API",
            "No fabricated technician names, work orders, or historical maintenance records are ever displayed."
          ) +
          "</td></tr>";
        return;
      }

      const items = Array.isArray(res.data) ? res.data : res.data.queue || [];
      statusBox.innerHTML =
        '<div class="callout callout-info"><strong>Priority plan updated:</strong> ' +
        UI.escapeHtml(items.length) + " bearings prioritized using live model alerts and <strong>user-entered assumptions</strong> (" +
        UI.escapeHtml(technicians) + " tech(s), " +
        UI.escapeHtml(durationMin) + " min/inspection, " +
        UI.escapeHtml(shiftHours) + " h shift).</div>";
      tbody.innerHTML = items
        .map(
          (item) =>
            "<tr>" +
            '<td class="num"><strong>#' + UI.escapeHtml(item.priority_rank) + "</strong></td>" +
            '<td class="mono">' + UI.escapeHtml(item.machine_code) + "</td>" +
            "<td>" + UI.riskBadge(item.risk_level) + "</td>" +
            '<td class="num">' + UI.renderValueOrUnavailable(item.urgency_window_hours, "h") + "</td>" +
            "<td>" + UI.escapeHtml(item.recommended_action) + "</td>" +
            '<td><span class="badge badge-assumption">User Assumption</span></td>' +
            "</tr>"
        )
        .join("");
    });
  }

  document.addEventListener("DOMContentLoaded", init);
})();
