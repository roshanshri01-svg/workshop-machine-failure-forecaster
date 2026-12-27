/* Dataset Explorer Page Controller — Live SQLite Records & Zero Mock Data */
(function () {
  "use strict";

  const UI = window.WMFF_UI;
  const API = window.WMFF_API;

  function renderDatasetsOffline() {
    document.getElementById("datasets-table-body").innerHTML =
      '<tr><td colspan="6">' +
      UI.renderEmptyState(
        "Dataset catalog awaiting backend API",
        "Connect /api/datasets to browse authentic NASA IMS metadata, checksums, licensing terms, and status for FEMTO-ST (hold) and Paderborn (pending)."
      ) +
      "</td></tr>";
    document.getElementById("measurements-table-body").innerHTML =
      '<tr><td colspan="8">' +
      UI.renderEmptyState(
        "Original measurements unavailable offline",
        "Use the filter controls once the backend API is running. Structurally unavailable sensors remain explicitly displayed as NULL."
      ) +
      "</td></tr>";
  }

  async function loadMeasurements() {
    const runCode = document.getElementById("meas-run-filter").value;
    const search = document.getElementById("meas-search-input").value.trim();
    const tbody = document.getElementById("measurements-table-body");
    const res = await API.listMeasurements({ run_code: runCode, search: search, page: 1, page_size: 25 });
    if (!res.ok || !res.data) {
      tbody.innerHTML = '<tr><td colspan="8">' + UI.renderEmptyState("Measurement records unavailable", res.error || "API error.") + "</td></tr>";
      return;
    }
    const items = res.data.items || [];
    if (!items.length) {
      tbody.innerHTML = '<tr><td colspan="8">' + UI.renderEmptyState("No matching records", "No authentic measurements matched your filter criteria.") + "</td></tr>";
      return;
    }
    tbody.innerHTML = items
      .map(
        (r) =>
          "<tr>" +
          '<td class="mono">' + UI.escapeHtml(r.snapshot_id) + "</td>" +
          '<td class="mono"><strong>' + UI.escapeHtml(r.machine_code) + "</strong></td>" +
          '<td class="mono" style="font-size:12px;">' + UI.escapeHtml(r.measured_at || "—") + "</td>" +
          '<td class="num text-right">' + UI.escapeHtml(r.channel_number) + "</td>" +
          '<td class="num text-right">' + UI.renderValueOrUnavailable(r.rms_value !== null ? r.rms_value.toFixed(5) : null) + "</td>" +
          '<td class="num text-right">' + UI.renderValueOrUnavailable(r.peak_abs_value !== null ? r.peak_abs_value.toFixed(5) : null) + "</td>" +
          "<td>" + UI.renderValueOrUnavailable(r.temperature_c, "°C") + "</td>" +
          "<td>" + UI.renderValueOrUnavailable(r.motor_current_a, "A") + "</td>" +
          "</tr>"
      )
      .join("");
  }

  function setupUpload() {
    const input = document.getElementById("csv-file-input");
    const dropzone = document.getElementById("csv-dropzone");
    const feedback = document.getElementById("csv-upload-feedback");
    const btn = document.getElementById("csv-upload-btn");
    let selectedFile = null;

    function handleFile(file) {
      const check = UI.validateCsvFile(file);
      selectedFile = check.valid ? file : null;
      btn.disabled = !check.valid;
      feedback.innerHTML =
        '<div class="callout ' + (check.valid ? "callout-info" : "callout-critical") + '">' +
        UI.escapeHtml(check.message) +
        "</div>";
    }

    input.addEventListener("change", (e) => handleFile(e.target.files[0]));
    dropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
      if (e.dataTransfer.files.length) handleFile(e.dataTransfer.files[0]);
    });

    btn.addEventListener("click", async () => {
      if (!selectedFile) return;
      btn.disabled = true;
      const fd = new FormData();
      fd.append("file", selectedFile);
      const res = await API.uploadCsv(fd);
      if (res.ok && res.data) {
        feedback.innerHTML =
          '<div class="callout callout-info"><strong>CSV Validated:</strong> ' +
          UI.escapeHtml(res.data.filename) + " — " + UI.escapeHtml(res.data.row_count) + " rows, " +
          UI.escapeHtml(res.data.null_or_missing_cells) + " NULL/missing cells. " +
          UI.escapeHtml(res.data.note) + "</div>";
      } else {
        feedback.innerHTML = '<div class="callout callout-warn">' + UI.escapeHtml(res.error) + "</div>";
      }
      btn.disabled = false;
    });
  }

  async function init() {
    UI.initShell("datasets", "Dataset Explorer");
    setupUpload();

    const runFilter = document.getElementById("meas-run-filter");
    const searchInput = document.getElementById("meas-search-input");
    runFilter.addEventListener("change", loadMeasurements);
    let timer = null;
    searchInput.addEventListener("input", () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(loadMeasurements, 250);
    });

    const dsRes = await API.listDatasets();
    if (!dsRes.ok) {
      renderDatasetsOffline();
      return;
    }

    const rows = Array.isArray(dsRes.data) ? dsRes.data : [];
    if (!rows.length) {
      renderDatasetsOffline();
      return;
    }

    document.getElementById("datasets-table-body").innerHTML = rows
      .map(
        (d) =>
          "<tr>" +
          "<td><strong>" + UI.escapeHtml(d.name) + '</strong><br><span class="panel-meta">' + UI.escapeHtml(d.version || "") + "</span></td>" +
          "<td>" + (d.status === "active" ? '<span class="badge badge-ok">Active</span>' : '<span class="badge badge-warn">' + UI.escapeHtml(d.status) + "</span>") + "</td>" +
          "<td>" + UI.escapeHtml(d.license_name || "See source") + "</td>" +
          '<td class="num">' + UI.renderValueOrUnavailable(d.sampling_rate_hz, "Hz") + "</td>" +
          '<td class="mono" style="font-size:11px;">' + UI.escapeHtml((d.archive_sha256 || "—").slice(0, 16)) + "</td>" +
          "<td>" + (d.source_url ? '<a href="' + UI.escapeHtml(d.source_url) + '" target="_blank" rel="noopener noreferrer">Official source</a>' : "—") + "</td>" +
          "</tr>"
      )
      .join("");

    await loadMeasurements();
  }

  document.addEventListener("DOMContentLoaded", init);
})();
