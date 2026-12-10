
// dashboard/static/app.js

const $ = (id) => document.getElementById(id);

let allIncidents = [];
let selectedIncidentId = null;

const csrfToken = document.querySelector(
  'meta[name="csrf-token"]'
).content;


function showNotice(message, isError = false) {
  const notice = $("notice");

  notice.textContent = message;
  notice.className = isError
    ? "notice visible error"
    : "notice visible";
}


function addText(parent, tag, value, className = "") {
  const element = document.createElement(tag);
  element.textContent = String(value ?? "—");

  if (className) {
    element.className = className;
  }

  parent.appendChild(element);
  return element;
}


function statusPill(value) {
  const status = String(value || "NOT QUEUED");
  const element = document.createElement("span");

  const known = [
    "CRITICAL", "MAJOR", "MINOR",
    "PENDING", "RUNNING", "COMPLETED", "FAILED"
  ];

  const cssClass = known.includes(status.toUpperCase())
    ? status.toLowerCase()
    : "neutral";

  element.className = `pill ${cssClass}`;
  element.textContent = status;

  return element;
}


function displayTime(value) {
  if (!value) return "—";

  const date = new Date(value);

  return Number.isNaN(date.getTime())
    ? String(value)
    : date.toLocaleString();
}


function filterIncidents() {
  const search = $("searchInput").value.trim().toLowerCase();
  const priority = $("priorityFilter").value;
  const aiStatus = $("aiFilter").value;

  return allIncidents.filter((item) => {
    const searchable = [
      item.incident_id,
      item.tower_id,
      item.alarm_type,
      item.alarm_id,
      item.source,
      item.priority,
      item.ai_status,
    ].join(" ").toLowerCase();

    const matchText = searchable.includes(search);

    const matchPriority =
      priority === "ALL" || item.priority === priority;

    const currentAI = item.ai_status || "NOT QUEUED";
    const matchAI =
      aiStatus === "ALL" || currentAI === aiStatus;

    return matchText && matchPriority && matchAI;
  });
}


function renderTable() {
  const body = $("incidentRows");
  body.replaceChildren();

  const records = filterIncidents();
  $("resultCount").textContent =
    `${records.length} of ${allIncidents.length} loaded incidents`;

  if (records.length === 0) {
    const row = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 7;
    cell.className = "empty";
    cell.textContent = "No incidents match your search or filters.";
    row.appendChild(cell);
    body.appendChild(row);
    return;
  }

  for (const incident of records) {
    const row = document.createElement("tr");

    addText(row, "td", incident.incident_id, "ticket-id");
    addText(row, "td", incident.tower_id);
    addText(row, "td", incident.alarm_type);

    const priorityCell = document.createElement("td");
    priorityCell.appendChild(statusPill(incident.priority));
    row.appendChild(priorityCell);

    const aiCell = document.createElement("td");
    aiCell.appendChild(statusPill(incident.ai_status));
    row.appendChild(aiCell);

    addText(row, "td", displayTime(incident.created_at));

    const actionCell = document.createElement("td");
    const button = document.createElement("button");

    button.className = "view-button";
    button.textContent = "View Details";
    button.addEventListener("click", () => {
      selectedIncidentId = incident.incident_id;
      renderDetails(incident);
      $("details").scrollIntoView({ behavior: "smooth" });
    });

    actionCell.appendChild(button);
    row.appendChild(actionCell);
    body.appendChild(row);
  }
}


function renderDetails(incident) {
  $("detailTitle").textContent = incident.incident_id;

  const severity = $("detailSeverity");
  severity.replaceWith(statusPill(incident.priority));

  // Keep the element ID available for future updates.
  const newSeverity = $("detailTitle")
    .parentElement.parentElement.lastElementChild;
  newSeverity.id = "detailSeverity";

  const container = $("incidentDetail");
  container.replaceChildren();

  const grid = document.createElement("div");
  grid.className = "detail-grid";

  const fields = [
    ["Tower / Site", incident.tower_id],
    ["Alarm type", incident.alarm_type],
    ["Severity", incident.priority],
    ["Incident status", incident.status],
    ["AI queue", incident.ai_status || "NOT QUEUED"],
    ["Attempts", incident.attempts ?? 0],
    ["Data source", incident.source],
    ["Alarm ID", incident.alarm_id],
    ["Created", displayTime(incident.created_at)],
  ];

  for (const [label, value] of fields) {
    const item = document.createElement("div");
    item.className = "detail-item";
    addText(item, "small", label);
    addText(item, "strong", value);
    grid.appendChild(item);
  }

  container.appendChild(grid);

  const analysisBox = document.createElement("section");
  analysisBox.className = "analysis-box";
  addText(analysisBox, "h3", "AI Diagnostic Analysis");

  if (!incident.analysis) {
    addText(
      analysisBox,
      "p",
      incident.last_error
        ? `Last processing error: ${incident.last_error}`
        : "No saved analysis yet. The AI worker may still be processing."
    );
  } else {
    const analysis = incident.analysis;

    addText(
      analysisBox,
      "p",
      `Possible cause: ${analysis.probable_cause || "Unknown"}`
    );

    addText(
      analysisBox,
      "p",
      `Confidence: ${analysis.confidence || "Unknown"}`
    );

    const checks = Array.isArray(analysis.recommended_checks)
      ? analysis.recommended_checks
      : [];

    const list = document.createElement("ol");

    for (const check of checks) {
      addText(list, "li", check);
    }

    analysisBox.appendChild(list);

    addText(
      analysisBox,
      "p",
      "Human verification required. No equipment commands executed."
    );
  }

  container.appendChild(analysisBox);
}


async function refreshIncidents() {
  try {
    const response = await fetch("/api/incidents", {
      cache: "no-store"
    });

    if (!response.ok) {
      throw new Error("Cannot retrieve incident records.");
    }

    const data = await response.json();
    allIncidents = data.incidents;

    $("totalCount").textContent = data.summary.total;
    $("criticalCount").textContent = data.summary.critical;
    $("pendingCount").textContent =
      data.summary.pending + data.summary.running;
    $("completedCount").textContent = data.summary.completed;

    $("connectionStatus").textContent = "Database Connected";
    renderTable();

    if (selectedIncidentId) {
      const selected = allIncidents.find(
        (item) => item.incident_id === selectedIncidentId
      );

      if (selected) renderDetails(selected);
    }

  } catch (error) {
    $("connectionStatus").textContent = "Connection Error";
    showNotice(error.message, true);
  }
}


async function generateIncidents() {
  const button = $("generateBtn");

  button.disabled = true;
  button.textContent = "Generating incidents...";

  try {
    const response = await fetch("/api/generate", {
      method: "POST",
      headers: {
        "X-CSRF-Token": csrfToken
      }
    });

    const result = await response.json();

    if (!response.ok) {
      throw new Error(result.error || "Generation failed.");
    }

    showNotice(
      result.message,
      Number(result.processed || 0) === 0
    );
    await refreshIncidents();

  } catch (error) {
    showNotice(error.message, true);

  } finally {
    button.disabled = false;
    button.textContent = "＋ Generate 5 Incidents";
  }
}


// Real interactive controls
$("generateBtn").addEventListener("click", generateIncidents);

$("searchInput").addEventListener("input", renderTable);
$("priorityFilter").addEventListener("change", renderTable);
$("aiFilter").addEventListener("change", renderTable);

$("clearFilters").addEventListener("click", () => {
  $("searchInput").value = "";
  $("priorityFilter").value = "ALL";
  $("aiFilter").value = "ALL";
  renderTable();
});

refreshIncidents();
setInterval(refreshIncidents, 5000);
$("searchBtn").addEventListener("click", renderTable);

async function refreshWorkerStatus() {
  const element = document.getElementById("aiWorkerStatus");

  try {
    const response = await fetch("/api/worker/status", {
      cache: "no-store"
    });

    if (!response.ok) {
      throw new Error("Worker unavailable");
    }

    const worker = await response.json();

    const isOnline = worker.status === "RUNNING";

    element.textContent = isOnline
      ? "● AI Worker Running"
      : `AI Worker: ${worker.status}`;

    element.className = isOnline
      ? "worker-indicator online"
      : "worker-indicator offline";

  } catch {
    element.textContent = "● AI Worker Offline";
    element.className = "worker-indicator offline";
  }
}

refreshWorkerStatus();
setInterval(refreshWorkerStatus, 5000);

// ==========================================
// TELECOMOPS V4 - SETTINGS & THEME
// ==========================================

const settingsButton = document.getElementById("settingsToggle");
const settingsMenu = document.getElementById("settingsMenu");

const themeButton = document.getElementById("themeToggle");
const themeText = document.getElementById("themeText");
const themeIcon = document.getElementById("themeIcon");

const THEME_KEY = "telecomops.theme";


function applyTheme(theme) {
  const selected = theme === "dark" ? "dark" : "light";

  document.documentElement.dataset.theme = selected;

  localStorage.setItem(THEME_KEY, selected);

  if (themeText) {
    themeText.textContent = selected === "dark"
      ? "Switch to Light Mode"
      : "Switch to Dark Mode";
  }

  if (themeIcon) {
    themeIcon.textContent = selected === "dark" ? "☀" : "☾";
  }
}


function closeSettings() {
  settingsMenu.hidden = true;
  settingsButton.setAttribute("aria-expanded", "false");
}


settingsButton.addEventListener("click", (event) => {
  event.stopPropagation();

  const opening = settingsMenu.hidden;

  settingsMenu.hidden = !opening;
  settingsButton.setAttribute("aria-expanded", String(opening));
});


themeButton.addEventListener("click", () => {
  const current = document.documentElement.dataset.theme;

  applyTheme(current === "dark" ? "light" : "dark");
});


document.addEventListener("click", (event) => {
  if (
    !settingsMenu.hidden &&
    !settingsMenu.contains(event.target) &&
    !settingsButton.contains(event.target)
  ) {
    closeSettings();
  }
});


document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") {
    closeSettings();
  }
});


// Restore the last selected theme.
applyTheme(localStorage.getItem(THEME_KEY) || "light");

async function analyzePendingIncidents() {
  const button = document.getElementById("analyzePendingBtn");

  button.disabled = true;
  button.textContent = "Starting AI analysis...";

  try {
    const response = await fetch(
      "/api/analysis/process-pending",
      {
        method: "POST",
        headers: {
          "X-CSRF-Token": csrfToken
        }
      }
    );

    const result = await response.json();

    if (!response.ok) {
      throw new Error(
        result.error || "Unable to start AI analysis."
      );
    }

    showNotice(result.message);

    await refreshIncidents();

    if (typeof refreshWorkerStatus === "function") {
      await refreshWorkerStatus();
    }

  } catch (error) {
    showNotice(error.message, true);

  } finally {
    button.disabled = false;
    button.textContent = "◈ Analyze Pending";
  }
}

document.getElementById("analyzePendingBtn")
  .addEventListener("click", analyzePendingIncidents);

async function initializeRolePreview() {
  const section = document.getElementById(
    "rolePreviewSection"
  );

  if (!section) return;

  try {
    const response = await fetch("/api/role-preview");

    // Operators and Viewers cannot access role switching.
    if (!response.ok) return;

    const data = await response.json();

    section.hidden = false;

    const activeRole = data.preview_active
      ? data.effective_role
      : "";

    const buttons = section.querySelectorAll(
      "[data-preview-role]"
    );

    buttons.forEach(button => {
      const selected =
        button.dataset.previewRole === activeRole;

      button.classList.toggle("active", selected);

      button.setAttribute(
        "aria-pressed",
        String(selected)
      );
    });

    if (data.preview_active) {
      const banner = document.createElement("div");

      banner.className = "role-preview-banner";

      banner.textContent =
        `PREVIEW MODE: ${data.effective_role} — ` +
        `Your actual account remains ${data.actual_role}.`;

      const main = document.querySelector("main");

      if (main) {
        main.prepend(banner);
      }
    }

  } catch (error) {
    console.error("Role preview unavailable", error);
  }
}


async function switchPreviewRole(role) {
  const buttons = document.querySelectorAll(
    "[data-preview-role]"
  );

  buttons.forEach(button => button.disabled = true);

  try {
    const response = await fetch("/api/role-preview", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": csrfToken
      },
      body: JSON.stringify({
        role: role
      })
    });

    const result = await response.json();

    if (!response.ok) {
      throw new Error(
        result.error || "Unable to switch role"
      );
    }

    // Reload the NOC with the selected permissions.
    window.location.assign("/operations");

  } catch (error) {
    alert(error.message);
    buttons.forEach(button => button.disabled = false);
  }
}


document.querySelectorAll(
  "[data-preview-role]"
).forEach(button => {
  button.addEventListener("click", () => {
    switchPreviewRole(button.dataset.previewRole);
  });
});


initializeRolePreview();
