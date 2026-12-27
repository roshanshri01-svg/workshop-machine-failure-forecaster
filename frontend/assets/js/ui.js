/* Workshop Machine Failure Forecaster — Shared UI Shell & Helpers */
(function () {
  "use strict";

  const NAV_ITEMS = [
    { group: "Overview", items: [{ id: "dashboard", label: "Main Dashboard", href: "dashboard.html" }] },
    {
      group: "Data & Diagnostics",
      items: [
        { id: "datasets", label: "Dataset Explorer", href: "datasets.html" },
        { id: "predict", label: "AI Prediction", href: "predict.html" },
        { id: "analytics", label: "Analytics", href: "analytics.html" },
      ],
    },
    {
      group: "Operations",
      items: [
        { id: "inspections", label: "Inspection Planner", href: "inspections.html" },
        { id: "reports", label: "Reports", href: "reports.html" },
      ],
    },
  ];

  function escapeHtml(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function renderValueOrUnavailable(value, suffix) {
    if (value === null || value === undefined || value === "") {
      return '<span class="badge badge-neutral">Unavailable (NULL)</span>';
    }
    return '<span class="num">' + escapeHtml(value) + (suffix ? " " + escapeHtml(suffix) : "") + "</span>";
  }

  function riskBadge(level) {
    const key = String(level || "inconclusive").toLowerCase();
    if (key === "critical") return '<span class="badge badge-critical">Critical</span>';
    if (key === "high") return '<span class="badge badge-warn">High</span>';
    if (key === "moderate") return '<span class="badge badge-prediction">Moderate</span>';
    if (key === "low" || key === "normal") return '<span class="badge badge-ok">' + escapeHtml(key.charAt(0).toUpperCase() + key.slice(1)) + "</span>";
    return '<span class="badge badge-neutral">Inconclusive</span>';
  }

  function renderEmptyState(title, body) {
    return (
      '<div class="empty-state">' +
      '<div class="empty-state-title">' + escapeHtml(title) + "</div>" +
      '<div class="empty-state-body">' + escapeHtml(body) + "</div>" +
      "</div>"
    );
  }

  function initShell(activeId, pageTitle) {
    const sidebar = document.getElementById("wmff-sidebar");
    const backdrop = document.getElementById("wmff-backdrop");
    const topbarTitle = document.getElementById("wmff-topbar-title");
    const menuBtn = document.getElementById("wmff-menu-toggle");

    if (topbarTitle && pageTitle) {
      topbarTitle.textContent = pageTitle;
    }

    if (sidebar) {
      let navHtml =
        '<div class="sidebar-brand">' +
        '<div class="brand-mark" aria-hidden="true">WM</div>' +
        '<div><div class="brand-title">Failure Forecaster</div><div class="brand-sub">Industrial Bearing Analytics</div></div>' +
        "</div>" +
        '<nav class="sidebar-nav" aria-label="Primary navigation">';

      NAV_ITEMS.forEach((grp) => {
        navHtml += '<div class="nav-group-label">' + escapeHtml(grp.group) + "</div>";
        grp.items.forEach((item) => {
          const activeClass = item.id === activeId ? " active" : "";
          navHtml +=
            '<a class="nav-link' + activeClass + '" href="' + item.href + '"' +
            (item.id === activeId ? ' aria-current="page"' : "") + ">" +
            '<span class="nav-dot" aria-hidden="true"></span>' +
            "<span>" + escapeHtml(item.label) + "</span></a>";
        });
      });

      navHtml +=
        '<div class="nav-group-label">Project</div>' +
        '<a class="nav-link" href="../index.html"><span class="nav-dot" aria-hidden="true"></span><span>Landing Page</span></a>' +
        "</nav>" +
        '<div class="sidebar-footer">' +
        "<strong>Real-World Data Only</strong><br>" +
        "Primary: NASA IMS (9,464 snapshots). Zero synthetic or dummy records." +
        "</div>";

      sidebar.innerHTML = navHtml;
    }

    function setDrawer(open) {
      if (sidebar) sidebar.classList.toggle("open", open);
      if (backdrop) backdrop.classList.toggle("open", open);
      if (menuBtn) menuBtn.setAttribute("aria-expanded", String(open));
    }

    if (menuBtn) {
      menuBtn.addEventListener("click", () => setDrawer(!sidebar.classList.contains("open")));
    }
    if (backdrop) {
      backdrop.addEventListener("click", () => setDrawer(false));
    }

    checkApiStatus();
  }

  async function checkApiStatus() {
    const pill = document.getElementById("wmff-api-status");
    if (!pill || !window.WMFF_API) return;
    const res = await window.WMFF_API.health();
    if (res.ok) {
      pill.classList.add("connected");
      pill.innerHTML = '<span class="dot" aria-hidden="true"></span><span>API Connected</span>';
    } else {
      pill.classList.remove("connected");
      pill.innerHTML = '<span class="dot" aria-hidden="true"></span><span>UI Preview · Stage 7 API Pending</span>';
    }
  }

  function validateCsvFile(file) {
    const cfg = window.WMFF_CONFIG;
    if (!file) return { valid: false, message: "Please select a CSV file." };
    const lowerName = (file.name || "").toLowerCase();
    if (!lowerName.endsWith(cfg.allowedUploadExtension)) {
      return { valid: false, message: "Only .csv files are permitted." };
    }
    if (file.size === 0) {
      return { valid: false, message: "Selected CSV file is empty." };
    }
    if (file.size > cfg.maxUploadBytes) {
      return { valid: false, message: "File exceeds the 10 MB maximum upload limit." };
    }
    return { valid: true, message: "Ready for server-side schema validation: " + file.name + " (" + (file.size / 1024).toFixed(1) + " KB)." };
  }

  window.WMFF_UI = Object.freeze({
    escapeHtml,
    renderValueOrUnavailable,
    riskBadge,
    renderEmptyState,
    initShell,
    validateCsvFile,
  });
})();
