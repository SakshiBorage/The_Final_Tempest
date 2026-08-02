// Vanilla JS - pure HTTP client + rendering layer.
// No classification/aggregation logic here: every number and label comes
// straight from the backend's /analytics/latest response. The dashboard
// never uploads anything or triggers classification itself - it just reads
// whatever the scheduled (or manually-triggered) report generation produced.

const BACKEND_URL = "http://localhost:8000";

const statusEl = document.getElementById("status");
const emptyStateSection = document.getElementById("empty-state");
const resultsSection = document.getElementById("results");
const generateNowBtn = document.getElementById("generate-now-btn");
const submitText = document.getElementById("submit-text");
const submitBtn = document.getElementById("submit-btn");
const submitResult = document.getElementById("submit-result");

let charts = {};
let allResults = [];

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

submitBtn.addEventListener("click", async () => {
  const feedback = submitText.value.trim();
  if (!feedback) return;

  submitBtn.disabled = true;
  submitResult.hidden = true;

  try {
    const response = await fetch(`${BACKEND_URL}/classify`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ feedback }),
    });

    if (!response.ok) {
      const errorBody = await response.json().catch(() => ({}));
      throw new Error(errorBody.detail || `Request failed (${response.status})`);
    }

    const result = await response.json();
    submitResult.hidden = false;
    submitResult.classList.remove("error");
    submitResult.innerHTML =
      `Classified as <strong>${result.primary_category}</strong> / ` +
      `<strong>${result.primary_theme}</strong> ` +
      `(<span class="pill ${sentimentPillClass(result.sentiment)}">${result.sentiment}</span> ` +
      `<span class="pill ${urgencyPillClass(result.urgency)}">${result.urgency}</span>) ` +
      `- persisted, will count toward the next report.`;
    submitText.value = "";
  } catch (err) {
    submitResult.hidden = false;
    submitResult.classList.add("error");
    submitResult.textContent = `Error: ${err.message}`;
  } finally {
    submitBtn.disabled = false;
  }
});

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

function setStatus(message, isError) {
  statusEl.hidden = !message;
  statusEl.textContent = message;
  statusEl.classList.toggle("error", isError);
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
  renderCharts(analytics);
  renderCategoryFilter(analytics.category_distribution);
  renderTable(allResults);

  resultsSection.hidden = false;
}

function formatDate(iso) {
  return new Date(iso).toLocaleString();
}

function renderExecutiveSummary(text) {
  document.getElementById("executive-summary").textContent = text;
}

function renderKpis(totalFeedback, analytics) {
  const kpis = [
    ["Feedback (7-day window)", totalFeedback],
    ["Positive %", `${analytics.positive_pct.toFixed(1)}%`],
    ["Negative %", `${analytics.negative_pct.toFixed(1)}%`],
    ["Avg Sentiment Score", analytics.avg_sentiment_score.toFixed(2)],
    ["High Urgency", analytics.high_urgency_count],
    ["Actionable", analytics.actionable_count],
    ["Top Category", analytics.top_category || "-"],
    ["Top Theme (overall)", analytics.top_theme || "-"],
    ["Top Theme (in Top Category)", analytics.top_theme_in_top_category || "-"],
  ];

  const grid = document.getElementById("kpi-grid");
  grid.innerHTML = kpis
    .map(
      ([label, value]) => `
      <div class="kpi-card">
        <span class="kpi-label">${label}</span>
        <span class="kpi-value">${value}</span>
      </div>`
    )
    .join("");
}

const SENTIMENT_COLORS = { Positive: "#17974a", Neutral: "#8a8f9c", Negative: "#dc3d3d" };
const URGENCY_COLORS = { Low: "#2f9e52", Medium: "#dd9d2b", High: "#dc3d3d" };
const DEFAULT_COLOR = "#3a5cff";

function renderCharts(analytics) {
  renderBarChart("chart-category", analytics.category_distribution);
  renderBarChart("chart-sentiment", analytics.sentiment_distribution, SENTIMENT_COLORS);
  renderBarChart("chart-urgency", analytics.urgency_distribution, URGENCY_COLORS);
  renderBarChart("chart-urgency-rollup", analytics.urgency_rollup_distribution, URGENCY_COLORS);
  renderBarChart("chart-theme", analytics.theme_distribution);
}

function renderBarChart(canvasId, distribution, colorMap) {
  const ctx = document.getElementById(canvasId);
  const labels = Object.keys(distribution);
  const values = Object.values(distribution);
  const colors = colorMap ? labels.map((l) => colorMap[l] || DEFAULT_COLOR) : DEFAULT_COLOR;

  if (charts[canvasId]) {
    charts[canvasId].destroy();
  }

  charts[canvasId] = new Chart(ctx, {
    type: "bar",
    data: {
      labels,
      datasets: [
        {
          label: "Count",
          data: values,
          backgroundColor: colors,
          borderRadius: 6,
          maxBarThickness: 48,
        },
      ],
    },
    options: {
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
          grid: { display: false },
          ticks: { font: { family: "Inter, sans-serif", size: 11 } },
        },
        y: {
          title: { display: true, text: "Number of tickets", font: { size: 11 } },
          beginAtZero: true,
          ticks: { precision: 0, font: { family: "Inter, sans-serif", size: 11 } },
          grid: { color: "#eef0f6" },
        },
      },
    },
  });
}

function renderCategoryFilter(categoryDistribution) {
  const select = document.getElementById("category-filter");
  select.innerHTML = Object.keys(categoryDistribution)
    .sort()
    .map((category) => `<option value="${category}">${category}</option>`)
    .join("");

  select.onchange = () => {
    const selected = Array.from(select.selectedOptions).map((o) => o.value);
    const filtered = selected.length
      ? allResults.filter((r) => selected.includes(r.primary_category))
      : allResults;
    renderTable(filtered);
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

function renderTable(rows) {
  const tbody = document.getElementById("results-tbody");
  tbody.innerHTML = rows
    .map(
      (r) => `
      <tr>
        <td>${r.ticket_id}</td>
        <td>${r.primary_category}</td>
        <td>${r.primary_theme}</td>
        <td><span class="pill ${sentimentPillClass(r.sentiment)}">${r.sentiment}</span></td>
        <td>${r.sentiment_score.toFixed(2)}</td>
        <td><span class="pill ${urgencyPillClass(r.urgency)}">${r.urgency}</span></td>
        <td>${r.actionable ? "Yes" : "No"}</td>
      </tr>`
    )
    .join("");
}
