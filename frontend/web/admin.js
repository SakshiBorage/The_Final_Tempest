// Admin dashboard - pure HTTP client + rendering layer. No classification/
// aggregation logic here: every number and label comes straight from the
// backend. The weekly report section reads whatever the scheduled (or
// manually-triggered) report generation produced (/analytics/latest); the
// batch upload section reads the direct response of a CSV upload
// (/classify/csv) - the two are rendered into separate DOM sections so a
// one-off batch's numbers are never confused with the real rolling report.

const BACKEND_URL = "http://localhost:8000";

const statusEl = document.getElementById("status");
const emptyStateSection = document.getElementById("empty-state");
const resultsSection = document.getElementById("results");
const generateNowBtn = document.getElementById("generate-now-btn");
const chatMessages = document.getElementById("chat-messages");
const chatInput = document.getElementById("chat-input");
const chatSendBtn = document.getElementById("chat-send-btn");
const batchStatusEl = document.getElementById("batch-status");
const csvFileInput = document.getElementById("csv-file-input");
const csvFileName = document.getElementById("csv-file-name");
const csvUploadBtn = document.getElementById("csv-upload-btn");
const batchResultsSection = document.getElementById("batch-results");

csvFileInput.addEventListener("change", () => {
  csvFileName.textContent = csvFileInput.files[0]?.name || "Choose CSV file...";
});

let charts = {};
let allResults = [];
let allBatchResults = [];

document.addEventListener("DOMContentLoaded", loadLatestReport);

document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab-content").forEach((section) => (section.hidden = true));

    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).hidden = false;

    // Charts rendered while their tab was hidden compute a 0-size canvas -
    // force a resize now that the container is actually visible.
    if (btn.dataset.tab === "dashboard") {
      Object.values(charts).forEach((chart) => chart.resize());
    }
  });
});

chatSendBtn.addEventListener("click", sendChatMessage);
chatInput.addEventListener("keydown", (e) => {
  if (e.key === "Enter") sendChatMessage();
});

async function sendChatMessage() {
  const question = chatInput.value.trim();
  if (!question) return;

  chatSendBtn.disabled = true;
  chatInput.disabled = true;

  appendChatMessage("user", question);
  const botBubble = appendChatMessage("bot", "Thinking...", true);

  try {
    const response = await fetch(`${BACKEND_URL}/assistant/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
    });

    if (!response.ok) {
      const errorBody = await response.json().catch(() => ({}));
      throw new Error(errorBody.detail || `Request failed (${response.status})`);
    }

    const data = await response.json();
    botBubble.textContent = data.answer;
    botBubble.classList.remove("chat-bubble--loading");
  } catch (err) {
    botBubble.textContent = `Error: ${err.message}`;
    botBubble.classList.remove("chat-bubble--loading");
    botBubble.classList.add("chat-bubble--error");
  } finally {
    chatSendBtn.disabled = false;
    chatInput.disabled = false;
    chatInput.value = "";
    chatInput.focus();
  }
}

function appendChatMessage(role, text, loading = false) {
  const messageEl = document.createElement("div");
  messageEl.className = `chat-message chat-message--${role}`;

  const bubbleEl = document.createElement("div");
  bubbleEl.className = `chat-bubble${loading ? " chat-bubble--loading" : ""}`;
  bubbleEl.textContent = text;

  messageEl.appendChild(bubbleEl);
  chatMessages.appendChild(messageEl);
  chatMessages.scrollTop = chatMessages.scrollHeight;

  return bubbleEl;
}

generateNowBtn.addEventListener("click", async () => {
  generateNowBtn.disabled = true;
  setStatus("Generating report...", false);

  try {
    const response = await fetch(`${BACKEND_URL}/analytics/generate-now`, { method: "POST" });
    if (!response.ok) {
      const errorBody = await response.json().catch(() => ({}));
      throw new Error(errorBody.detail || `Request failed (${response.status})`);
    }
    setStatus("", false);
    await loadLatestReport();
  } catch (err) {
    setStatus(`Error: ${err.message}`, true);
  } finally {
    generateNowBtn.disabled = false;
  }
});

csvUploadBtn.addEventListener("click", async () => {
  const file = csvFileInput.files[0];
  if (!file) {
    setBatchStatus("Choose a CSV file first.", true);
    return;
  }

  csvUploadBtn.disabled = true;
  setBatchStatus("Uploading and classifying - this can take a while for larger files...", false);

  const formData = new FormData();
  formData.append("file", file); // field name must match UploadFile param name in main.py

  try {
    // No Content-Type header set manually - the browser sets the correct
    // multipart/form-data boundary automatically for FormData bodies.
    const response = await fetch(`${BACKEND_URL}/classify/csv`, { method: "POST", body: formData });
    if (!response.ok) {
      const errorBody = await response.json().catch(() => ({}));
      throw new Error(errorBody.detail || `Request failed (${response.status})`);
    }
    setBatchStatus("", false);
    renderBatchResults(await response.json());
  } catch (err) {
    setBatchStatus(`Error: ${err.message}`, true);
  } finally {
    csvUploadBtn.disabled = false;
  }
});

function renderBatchResults(data) {
  allBatchResults = data.results;

  document.getElementById("batch-stats").textContent =
    `${data.processed}/${data.total_rows} processed (${data.processing_success_rate.toFixed(1)}%)` +
    (data.skipped ? `, ${data.skipped} skipped` : "");

  renderExecutiveSummary(data.executive_summary, "batch-executive-summary");
  renderKpis(allBatchResults.length, data.analytics, "batch-kpi-grid");
  renderCategoryFilter(data.analytics.category_distribution, allBatchResults, "batch-category-filter", "batch-results-tbody");
  renderTable(allBatchResults, "batch-results-tbody");

  // Same Safari chart-sizing fix as renderReport(): unhide BEFORE creating
  // charts, never after.
  batchResultsSection.hidden = false;
  renderCharts(data.analytics, "batch-chart");
}

async function loadLatestReport() {
  setStatus("Loading...", false);

  try {
    const response = await fetch(`${BACKEND_URL}/analytics/latest`);
    if (!response.ok) {
      const errorBody = await response.json().catch(() => ({}));
      throw new Error(errorBody.detail || `Request failed (${response.status})`);
    }

    const data = await response.json();
    setStatus("", false);

    if (data.report === null) {
      showEmptyState(data.next_run_at);
    } else {
      renderReport(data.report);
    }
  } catch (err) {
    setStatus(`Error: ${err.message}`, true);
  }
}

function setStatus(message, isError, el = statusEl) {
  el.hidden = !message;
  el.textContent = message;
  el.classList.toggle("error", isError);
}

function setBatchStatus(message, isError) {
  setStatus(message, isError, batchStatusEl);
}

function showEmptyState(nextRunAt) {
  resultsSection.hidden = true;
  emptyStateSection.hidden = false;
  document.getElementById("next-run-text").textContent = nextRunAt
    ? `First report generates at ${new Date(nextRunAt).toLocaleString()}, or click "Generate Now".`
    : `No schedule configured yet - click "Generate Now" to produce one.`;
}

function renderReport(report) {
  const { analytics } = report;
  allResults = report.results;
  emptyStateSection.hidden = true;

  document.getElementById("report-window").textContent =
    `Window: ${formatDate(report.window_start)} - ${formatDate(report.window_end)}`;
  document.getElementById("report-generated").textContent =
    `Generated ${formatDate(report.generated_at)}`;

  renderExecutiveSummary(report.executive_summary);
  renderKpis(allResults.length, analytics);
  renderCategoryFilter(analytics.category_distribution, allResults);
  renderTable(allResults);

  // Charts must be created AFTER the container is visible, not before -
  // Chart.js reads the canvas's rendered size at construction time, and a
  // canvas inside a display:none ancestor measures 0x0. Chromium browsers
  // often recover once the container appears later, but Safari does not
  // reliably re-measure a chart that was created at zero size - this was
  // rendering blank bars/graphs specifically in Safari.
  resultsSection.hidden = false;
  renderCharts(analytics);
}

function formatDate(iso) {
  return new Date(iso).toLocaleString();
}

function renderExecutiveSummary(text, elementId = "executive-summary") {
  document.getElementById(elementId).textContent = text;
}

function renderKpis(totalFeedback, analytics, gridId = "kpi-grid") {
  const kpis = [
    ["Total Feedback", totalFeedback, ""],
    ["Positive %", `${analytics.positive_pct.toFixed(1)}%`, "positive"],
    ["Negative %", `${analytics.negative_pct.toFixed(1)}%`, "negative"],
    ["Avg Sentiment Score", analytics.avg_sentiment_score.toFixed(2), ""],
    ["High Urgency", analytics.high_urgency_count, analytics.high_urgency_count > 0 ? "negative" : ""],
    ["Actionable", analytics.actionable_count, ""],
    ["Top Category", analytics.top_category ? formatCategoryLabel(analytics.top_category) : "-", ""],
    ["Top Theme (overall)", analytics.top_theme || "-", ""],
    ["Top Theme (in Top Category)", analytics.top_theme_in_top_category || "-", ""],
  ];

  const grid = document.getElementById(gridId);
  grid.innerHTML = kpis
    .map(
      ([label, value, tone]) => `
      <div class="kpi-card">
        <span class="kpi-label">${label}</span>
        <span class="kpi-value${tone ? ` kpi-value--${tone}` : ""}">${value}</span>
      </div>`
    )
    .join("");
}

const SENTIMENT_COLORS = { Positive: "#17974a", Neutral: "#8a8f9c", Negative: "#dc3d3d" };
const URGENCY_COLORS = { Low: "#2f9e52", Medium: "#dd9d2b", High: "#dc3d3d" };
const DEFAULT_COLOR = "#0b2545";

// Charts render the top N entries only - an open-ended distribution (theme,
// especially, since themes are discovered dynamically and can grow to
// dozens over time) becomes an unreadable wall of bars past this point. The
// underlying data (table, filters, KPIs) is never truncated - only the chart.
const MAX_CHART_ITEMS = 8;

function renderCharts(analytics, idPrefix = "chart") {
  renderBarChart(`${idPrefix}-category`, analytics.category_distribution, formatCategoryLabel);
  renderDoughnutChart(`${idPrefix}-sentiment`, analytics.sentiment_distribution, SENTIMENT_COLORS);
  renderUrgencyComparisonChart(
    `${idPrefix}-urgency-comparison`,
    analytics.urgency_distribution,
    analytics.urgency_rollup_distribution
  );
  renderBarChart(`${idPrefix}-theme`, analytics.theme_distribution);
}

// Sorts largest-first and keeps only the top MAX_CHART_ITEMS - defensive
// even though the backend already returns distributions pre-sorted, so the
// chart is never at the mercy of a future ordering change upstream.
function topEntries(distribution) {
  return Object.entries(distribution)
    .sort((a, b) => b[1] - a[1])
    .slice(0, MAX_CHART_ITEMS);
}

function renderBarChart(canvasId, distribution, labelFormatter) {
  const ctx = document.getElementById(canvasId);
  const entries = topEntries(distribution);
  const labels = labelFormatter ? entries.map(([l]) => labelFormatter(l)) : entries.map(([l]) => l);
  const values = entries.map(([, v]) => v);

  if (charts[canvasId]) {
    charts[canvasId].destroy();
  }

  charts[canvasId] = new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Tickets",
          data: values,
          backgroundColor: DEFAULT_COLOR,
          borderRadius: 6,
          maxBarThickness: 28,
        },
      ],
    },
    options: {
      // Horizontal bars - text labels (category names, theme phrases) read
      // left-to-right without truncation/rotation, unlike a vertical bar
      // chart's x-axis labels.
      indexAxis: "y",
      // Fills the fixed-height .chart-container from CSS instead of each
      // chart picking its own aspect ratio - keeps every card the same height.
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: false },
        tooltip: {
          backgroundColor: "#191c26",
          padding: 10,
          cornerRadius: 6,
        },
      },
      scales: {
        x: {
          beginAtZero: true,
          ticks: { precision: 0, font: { family: "Inter, sans-serif", size: 11 } },
          grid: { color: "#eef0f6" },
        },
        y: {
          grid: { display: false },
          ticks: { font: { family: "Inter, sans-serif", size: 11 } },
        },
      },
    },
  });
}

// Puts "primary issue" urgency and "including secondary issues" urgency
// side by side per level (Low/Medium/High) in one chart, instead of two
// separate near-identical-looking pie/doughnut charts - the actual insight
// (how much urgency was hiding in secondary issues) is only visible when
// the two numbers sit right next to each other for direct comparison.
function renderUrgencyComparisonChart(canvasId, primaryDist, rollupDist) {
  const ctx = document.getElementById(canvasId);
  const levels = ["Low", "Medium", "High"];

  if (charts[canvasId]) {
    charts[canvasId].destroy();
  }

  charts[canvasId] = new Chart(ctx, {
    type: "bar",
    data: {
      labels: levels,
      datasets: [
        {
          label: "Primary issue only",
          data: levels.map((l) => primaryDist[l] || 0),
          backgroundColor: levels.map((l) => URGENCY_COLORS[l]),
          borderRadius: 6,
          maxBarThickness: 40,
        },
        {
          label: "Including secondary issues",
          data: levels.map((l) => rollupDist[l] || 0),
          backgroundColor: levels.map((l) => `${URGENCY_COLORS[l]}66`), // same hue, lighter
          borderRadius: 6,
          maxBarThickness: 40,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          position: "bottom",
          labels: { font: { family: "Inter, sans-serif", size: 11 } },
        },
        tooltip: {
          backgroundColor: "#191c26",
          padding: 10,
          cornerRadius: 6,
        },
      },
      scales: {
        x: {
          grid: { display: false },
          ticks: { font: { family: "Inter, sans-serif", size: 11 } },
        },
        y: {
          beginAtZero: true,
          ticks: { precision: 0, font: { family: "Inter, sans-serif", size: 11 } },
          grid: { color: "#eef0f6" },
        },
      },
    },
  });
}

// Small, fixed-cardinality distributions (sentiment: 3 buckets, urgency: 3
// buckets) read as proportions more clearly in a doughnut than a bar chart -
// bars stay reserved for open-ended distributions (category, theme) where
// there can be many labels and comparing bar height is more natural.
function renderDoughnutChart(canvasId, distribution, colorMap) {
  const ctx = document.getElementById(canvasId);
  const labels = Object.keys(distribution);
  const values = Object.values(distribution);
  const colors = labels.map((l) => colorMap[l] || DEFAULT_COLOR);

  if (charts[canvasId]) {
    charts[canvasId].destroy();
  }

  charts[canvasId] = new Chart(ctx, {
    type: "doughnut",
    data: {
      labels,
      datasets: [
        {
          data: values,
          backgroundColor: colors,
          borderWidth: 2,
          borderColor: "#ffffff",
          hoverOffset: 6,
        },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: "62%",
      plugins: {
        legend: {
          position: "bottom",
          labels: {
            usePointStyle: true,
            pointStyle: "circle",
            padding: 14,
            font: { family: "Inter, sans-serif", size: 11 },
          },
        },
        tooltip: {
          backgroundColor: "#191c26",
          padding: 10,
          cornerRadius: 6,
        },
      },
    },
  });
}

// Backend category values are slugs (e.g. "flight_disruption") - display
// them as readable labels everywhere they show up (filter, table, KPIs),
// while filtering logic still matches on the raw slug value.
function formatCategoryLabel(category) {
  return category
    .split("_")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");
}

function renderCategoryFilter(categoryDistribution, resultsData, selectId = "category-filter", tbodyId = "results-tbody") {
  const select = document.getElementById(selectId);
  const options = Object.keys(categoryDistribution)
    .sort()
    .map((category) => `<option value="${category}">${formatCategoryLabel(category)}</option>`)
    .join("");
  select.innerHTML = `<option value="">All Categories</option>${options}`;

  select.onchange = () => {
    const selected = select.value;
    const filtered = selected ? resultsData.filter((r) => r.primary_category === selected) : resultsData;
    renderTable(filtered, tbodyId);
  };
}

function sentimentPillClass(sentiment) {
  return { Positive: "pill--positive", Neutral: "pill--neutral", Negative: "pill--negative" }[
    sentiment
  ] || "";
}

function urgencyPillClass(urgency) {
  return { High: "pill--high", Medium: "pill--medium", Low: "pill--low" }[urgency] || "";
}

function renderTable(rows, tbodyId = "results-tbody") {
  const tbody = document.getElementById(tbodyId);
  tbody.innerHTML = rows
    .map(
      (r) => `
      <tr>
        <td title="${r.ticket_id}">${r.ticket_id}</td>
        <td title="${formatCategoryLabel(r.primary_category)}">${formatCategoryLabel(r.primary_category)}</td>
        <td>${r.primary_theme}</td>
        <td><span class="pill ${sentimentPillClass(r.sentiment)}">${r.sentiment}</span></td>
        <td>${r.sentiment_score.toFixed(2)}</td>
        <td><span class="pill ${urgencyPillClass(r.urgency)}">${r.urgency}</span></td>
        <td>${r.actionable ? "Yes" : "No"}</td>
      </tr>`
    )
    .join("");
}
