// products.js

(function () {
  API.requireAuth();
  document.getElementById("app-shell").insertAdjacentHTML("afterbegin", UI.renderSidebar("products.html"));

  let allProducts = [];

  async function load() {
    try {
      const resp = await API.listProducts("?ordering=-created_at");
      allProducts = resp.results || resp;
      render();
    } catch (err) {
      document.querySelector("#products-table tbody").innerHTML = `<tr><td colspan="7" class="empty-state">Could not load products.</td></tr>`;
    }
  }

  function render() {
    const search = document.getElementById("search-input").value.toLowerCase().trim();
    const category = document.getElementById("category-filter").value;
    const source = document.getElementById("source-filter").value;

    const filtered = allProducts.filter((p) => {
      const matchesSearch = !search || [p.name, p.brand, p.batch_number]
        .some((f) => (f || "").toLowerCase().includes(search));
      const matchesCategory = !category || p.category === category;
      const matchesSource = !source || p.source === source;
      return matchesSearch && matchesCategory && matchesSource;
    });

    const tbody = document.querySelector("#products-table tbody");
    if (!filtered.length) {
      tbody.innerHTML = `<tr><td colspan="7" class="empty-state">No products match your filters.</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered.map((p) => `
      <tr class="clickable" onclick="window.location.href='results.html?inspection=${p.inspection}'">
        <td>${UI.escapeHtml(p.name || "Unnamed product")}</td>
        <td>${UI.escapeHtml(p.brand || "—")}</td>
        <td>${UI.escapeHtml(p.category)}</td>
        <td>${UI.escapeHtml(p.source)}</td>
        <td>${UI.escapeHtml(p.batch_number || "—")}</td>
        <td>${p.latest_compliance_status ? UI.badge(p.latest_compliance_status) : `<span class="text-muted">Not scanned</span>`}</td>
        <td>${p.latest_compliance_score !== null && p.latest_compliance_score !== undefined ? `${p.latest_compliance_score}/100` : "—"}</td>
      </tr>
    `).join("");
  }

  document.getElementById("search-input").addEventListener("input", render);
  document.getElementById("category-filter").addEventListener("change", render);
  document.getElementById("source-filter").addEventListener("change", render);

  load();
})();
