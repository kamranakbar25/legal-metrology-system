// reports.js

(function () {
  API.requireAuth();
  document.getElementById("app-shell").insertAdjacentHTML("afterbegin", UI.renderSidebar("reports.html"));

  const params = new URLSearchParams(window.location.search);
  const reportId = params.get("report");
  const inspectionId = params.get("inspection");

  if (reportId) {
    document.getElementById("library-view").style.display = "none";
    document.getElementById("single-view").style.display = "block";
    loadSingleReport();
  } else {
    loadLibrary();
  }

  // ---- Library mode ----
  let allReports = [];

  async function loadLibrary() {
    try {
      const resp = await API.listReports();
      allReports = resp.results || resp;
      renderLibrary();
    } catch (err) {
      document.querySelector("#reports-table tbody").innerHTML = `<tr><td colspan="5" class="empty-state">Could not load reports.</td></tr>`;
    }
  }

  function renderLibrary() {
    const search = document.getElementById("search-input").value.toLowerCase().trim();
    const filtered = allReports.filter((r) => {
      if (!search) return true;
      return String(r.inspection).includes(search) || (r.generated_by_username || "").toLowerCase().includes(search);
    });

    const tbody = document.querySelector("#reports-table tbody");
    if (!filtered.length) {
      tbody.innerHTML = `<tr><td colspan="5" class="empty-state">No reports match your search. Generate one from a Compliance Result page.</td></tr>`;
      return;
    }

    tbody.innerHTML = filtered.map((r) => `
      <tr class="clickable" onclick="window.location.href='reports.html?report=${r.id}&inspection=${r.inspection}'">
        <td>#${r.id}</td>
        <td>Inspection #${r.inspection}</td>
        <td>${UI.escapeHtml(r.generated_by_username)}</td>
        <td>${UI.formatDateTime(r.generated_at)}</td>
        <td>${r.pdf_file ? "PDF " : ""}${r.docx_file ? "DOCX" : ""}</td>
      </tr>
    `).join("");
  }

  document.getElementById("search-input")?.addEventListener("input", renderLibrary);

  // ---- Single-report mode ----
  async function loadSingleReport() {
    try {
      const reports = await API.listReports();
      const list = reports.results || reports;
      const report = list.find((r) => r.id == reportId);
      if (!report) throw new Error("not found");

      document.getElementById("report-subtitle").textContent =
        `Inspection #${report.inspection} — generated ${UI.formatDateTime(report.generated_at)} by ${report.generated_by_username}`;

      const base = API.BASE_URL.replace(/\/api$/, "");
      document.getElementById("report-card").innerHTML = `
        <p>Report generated successfully. Download below, or preview the PDF inline.</p>
        <div style="display:flex; gap:10px; margin-bottom:16px;">
          ${report.pdf_file ? `<button class="btn btn-primary" id="download-pdf-btn">Download PDF</button>` : ""}
          ${report.docx_file ? `<button class="btn" id="download-docx-btn">Download DOCX</button>` : ""}
        </div>
        ${report.pdf_file ? `<iframe src="${base}${report.pdf_file}" style="width:100%; height:70vh; border:1px solid var(--color-border); border-radius:6px;"></iframe>` : ""}
      `;

      if (report.pdf_file) {
        document.getElementById("download-pdf-btn").addEventListener("click", async (e) => {
          const btn = e.target;
          btn.disabled = true; btn.textContent = "Downloading…";
          try {
            await API.downloadReportFile(report.id, "pdf", `inspection_${report.inspection}_report.pdf`);
          } catch (err) {
            alert("Could not download PDF.");
          } finally {
            btn.disabled = false; btn.textContent = "Download PDF";
          }
        });
      }
      if (report.docx_file) {
        document.getElementById("download-docx-btn").addEventListener("click", async (e) => {
          const btn = e.target;
          btn.disabled = true; btn.textContent = "Downloading…";
          try {
            await API.downloadReportFile(report.id, "docx", `inspection_${report.inspection}_report.docx`);
          } catch (err) {
            alert("Could not download DOCX.");
          } finally {
            btn.disabled = false; btn.textContent = "Download DOCX";
          }
        });
      }
    } catch (err) {
      document.getElementById("report-card").innerHTML = `<div class="empty-state">Could not load this report.</div>`;
    }
  }
})();
