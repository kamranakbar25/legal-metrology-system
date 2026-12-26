// dashboard.js

(function () {
  API.requireAuth();
  document.getElementById("app-shell").insertAdjacentHTML("afterbegin", UI.renderSidebar("dashboard.html"));

  async function load() {
    let d;
    try {
      d = await API.getDashboard();
    } catch (err) {
      document.getElementById("stat-grid").innerHTML = `<div class="empty-state">Could not load dashboard data.</div>`;
      return;
    }

    document.getElementById("stat-grid").innerHTML = `
      ${statCard(d.total_inspections, "Total Inspections")}
      ${statCard(d.products_scanned, "Products Scanned")}
      ${statCard(d.compliant_products, "Compliant")}
      ${statCard(d.non_compliant_products, "Non-Compliant")}
      ${statCard(d.review_required_products, "Review Required")}
    `;

    renderChart(d.compliant_products, d.non_compliant_products, d.review_required_products);
    renderRecent(d.recent_inspections);
    renderCommonViolations(d.most_common_violations);
  }

  function statCard(value, label) {
    return `<div class="stat-card"><div class="value">${value}</div><div class="label">${UI.escapeHtml(label)}</div></div>`;
  }

  function renderChart(compliant, nonCompliant, review) {
    const canvas = document.getElementById("compliance-chart");
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);

    const data = [
      { label: "Compliant", value: compliant, color: "#1a7a3c" },
      { label: "Non-Compliant", value: nonCompliant, color: "#a11d1d" },
      { label: "Review Required", value: review, color: "#93701a" },
    ];
    const max = Math.max(1, ...data.map((d) => d.value));
    const chartHeight = 160, baseY = 190, barWidth = 90, gap = 60;
    let x = 50;

    ctx.font = "12px sans-serif";
    data.forEach((d) => {
      const barHeight = (d.value / max) * chartHeight;
      ctx.fillStyle = d.color;
      ctx.fillRect(x, baseY - barHeight, barWidth, barHeight);
      ctx.fillStyle = "#1a1a1a";
      ctx.textAlign = "center";
      ctx.fillText(d.value, x + barWidth / 2, baseY - barHeight - 6);
      ctx.fillStyle = "#5c6b7a";
      ctx.fillText(d.label, x + barWidth / 2, baseY + 18);
      x += barWidth + gap;
    });
  }

  function renderRecent(items) {
    const tbody = document.querySelector("#recent-table tbody");
    if (!items || items.length === 0) {
      tbody.innerHTML = `<tr><td colspan="4" class="empty-state">No inspections yet.</td></tr>`;
      return;
    }
    tbody.innerHTML = items.map((i) => `
      <tr class="clickable" onclick="window.location.href='results.html?inspection=${i.id}'">
        <td>#${i.id}</td>
        <td>${UI.escapeHtml(i.market_name || i.location)}</td>
        <td>${UI.formatDateTime(i.date_time)}</td>
        <td>${UI.badge(i.status)}</td>
      </tr>
    `).join("");
  }

  function renderCommonViolations(items) {
    const tbody = document.querySelector("#common-violations-table tbody");
    if (!items || items.length === 0) {
      tbody.innerHTML = `<tr><td colspan="2" class="empty-state">No violations recorded yet.</td></tr>`;
      return;
    }
    tbody.innerHTML = items.map((v) => `
      <tr><td>${UI.escapeHtml(v.field)}</td><td>${v.count}</td></tr>
    `).join("");
  }

  load();
})();
