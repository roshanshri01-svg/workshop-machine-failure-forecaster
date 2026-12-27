/* Reports Page Controller — Zero Fake Downloads */
(function () {
  "use strict";

  const UI = window.WMFF_UI;
  const API = window.WMFF_API;

  async function init() {
    UI.initShell("reports", "Reports");
    const statusBox = document.getElementById("reports-status");

    document.querySelectorAll("[data-export-format]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const format = btn.getAttribute("data-export-format");
        const scope = document.getElementById("report-scope").value;
        const model = document.getElementById("report-model").value;
        const health = await API.health();
        if (!health.ok) {
          statusBox.innerHTML =
            '<div class="callout callout-warn"><strong>Backend not connected:</strong> Live ' +
            UI.escapeHtml(format.toUpperCase()) +
            " report generation runs server-side via <code>/api/reports/export</code> in Stage 7. No placeholder file is downloaded.</div>";
          return;
        }
        window.location.href = API.exportReportUrl({ format, scope, model_version: model });
      });
    });
  }

  document.addEventListener("DOMContentLoaded", init);
})();
