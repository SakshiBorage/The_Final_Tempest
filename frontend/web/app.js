// Vanilla JS - pure HTTP client + rendering layer.
// No classification/aggregation logic here: every number and label comes
// straight from the backend's /classify/csv response.

const BACKEND_URL = "http://localhost:8000";

const fileInput = document.getElementById("csv-file");
const fileNameLabel = document.getElementById("file-name");
const processBtn = document.getElementById("process-btn");
const statusEl = document.getElementById("status");
const resultsSection = document.getElementById("results");

let charts = {};
let allResults = [];

fileInput.addEventListener("change", () => {
  const file = fileInput.files[0];
  fileNameLabel.textContent = file ? file.name : "No file chosen";
  processBtn.disabled = !file;
});

processBtn.addEventListener("click", async () => {
  const file = fileInput.files[0];
  if (!file) return;

  setStatus("Processing CSV...", false);
  processBtn.disabled = true;
  resultsSection.hidden = true;

  try {
    const formData = new FormData();
    formData.append("file", file);

    const response = await fetch(`${BACKEND_URL}/classify/csv`, {
      method: "POST",
      body: formData,
    });

    if (!response.ok) {
      const errorBody = await response.json().catch(() => ({}));
      throw new Error(errorBody.detail || `Request failed (${response.status})`);
    }

    const data = await response.json();
    renderResults(data);
    setStatus("", false);
    statusEl.hidden = true;
  } catch (err) {
    setStatus(`Error: ${err.message}`, true);
  } finally {
    processBtn.disabled = false;
  }
});

function setStatus(message, isError) {
  statusEl.hidden = !message;
  statusEl.textContent = message;
  statusEl.classList.toggle("error", isError);
}

function renderResults(data) {
  const { analytics } = data;
  allResults = data.results;

  renderExecutiveSummary(data.executive_summary);
  renderKpis(data, analytics);
  renderSkipReasons(data);
  renderCharts(analytics);
  renderCategoryFilter(analytics.category_distribution);
  renderTable(allResults);

  resultsSection.hidden = false;
}

function renderExecutiveSummary(text) {
  document.getElementById("executive-summary").textContent = text;
}

function renderKpis(data, analytics) {
  const kpis = [
    ["Total Feedback", data.total_rows],
    ["Processed", data.processed],
    ["Skipped Rows", data.skipped],
    ["Processing Success Rate", `${data.processing_success_rate.toFixed(1)}%`],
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

function renderSkipReasons(data) {
  const section = document.getElementById("skip-reasons-section");
  const reasons = data.skip_reasons || {};
  const entries = Object.entries(reasons);

  if (entries.length === 0) {
    section.hidden = true;
    return;
  }

  section.hidden = false;
  document.getElementById("skip-reasons-summary").textContent =
    `Why ${data.skipped} row(s) were skipped`;
  document.getElementById("skip-reasons-list").innerHTML = entries
    .map(([reason, count]) => `<li>${reason.replace(/_/g, " ")}: ${count}</li>`)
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
