// history.js

(function () {
  API.requireAuth();
  document.getElementById("app-shell").insertAdjacentHTML("afterbegin", UI.renderSidebar("history.html"));

  let allInspections = [];

  async function load() {
    try {
      const resp = await API.listInspections("?ordering=-date_time");
      allInspections = resp.results || resp;
      render();
    } catch (err) {
      document.querySelector("#history-table tbody").innerHTML = `<tr><td colspan="6" class="empty-state">Could not load inspections.</td></tr>`;
    }
  }

  function render() {
    const search = document.getElementById("search-input").value.toLowerCase().trim();
    const status = document.getElementById("status-filter").value;

    let filtered = allInspections.filter((i) => {
      const matchesSearch = !search || [i.market_name, i.location, i.seller_name]
        .some((f) => (f || "").toLowerCase().includes(search));
      const matchesStatus = !status || i.status === status;
      return matchesSearch && matchesStatus;
    });

    const tbody = document.querySelector("#history-table tbody");
    if (!filtered.length) {
      tbody.innerHTML = `<tr><td colspan="6" class="empty-state">No inspections match your filters.</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered.map((i) => `
      <tr class="clickable" onclick="window.location.href='results.html?inspection=${i.id}'">
        <td>#${i.id}</td>
        <td>${UI.escapeHtml(i.market_name || i.location)}</td>
        <td>${UI.escapeHtml((i.inspector_detail && i.inspector_detail.username) || "—")}</td>
        <td>${UI.formatDateTime(i.date_time)}</td>
        <td>${UI.badge(i.status)}</td>
        <td>${i.product_count}</td>
      </tr>
    `).join("");
  }

  document.getElementById("search-input").addEventListener("input", render);
  document.getElementById("status-filter").addEventListener("change", render);

  load();
})();
