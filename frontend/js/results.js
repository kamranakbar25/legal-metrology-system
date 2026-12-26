// results.js

(function () {
  API.requireAuth();
  document.getElementById("app-shell").insertAdjacentHTML("afterbegin", UI.renderSidebar("history.html"));

  const params = new URLSearchParams(window.location.search);
  const inspectionId = params.get("inspection");
  const user = API.getCurrentUser();

  const DECLARATION_FIELDS = [
    ["product_name", "Product Name"], ["manufacturer_name", "Manufacturer"],
    ["manufacturer_address", "Manufacturer Address"], ["net_quantity", "Net Quantity"],
    ["mrp", "MRP"], ["manufacturing_date", "Manufacturing Date"],
    ["consumer_care", "Consumer Care"], ["country_of_origin", "Country of Origin"],
  ];

  let cachedProducts = {}; // productId -> { product, checks, violations, declarations }

  async function init() {
    if (!inspectionId) {
      document.getElementById("products-container").innerHTML = `<div class="empty-state">No inspection selected.</div>`;
      return;
    }
    try {
      const inspection = await API.getInspection(inspectionId);
      document.getElementById("inspection-summary").textContent =
        `Inspection #${inspection.id} — ${inspection.market_name || inspection.location} — ${UI.formatDateTime(inspection.date_time)}`;

      const productsResp = await API.listProducts(`?inspection=${inspectionId}`);
      const products = productsResp.results || productsResp;

      if (!products.length) {
        document.getElementById("products-container").innerHTML = `<div class="empty-state">No products scanned yet for this inspection. <a href="scanner.html?inspection=${inspectionId}">Scan a product</a>.</div>`;
        return;
      }

      const container = document.getElementById("products-container");
      container.innerHTML = "";
      for (const product of products) {
        const [checks, violations, declarations] = await Promise.all([
          fetchAll(`/compliance-checks/?product=${product.id}`),
          fetchAll(`/violations/?product=${product.id}`),
          fetchAll(`/declarations/?product=${product.id}`),
        ]);
        cachedProducts[product.id] = { product, checks, violations, declarations };
        container.insertAdjacentHTML("beforeend", renderProductBlock(product, checks, violations, declarations));
      }

      attachViolationClickHandlers();
    } catch (err) {
      document.getElementById("products-container").innerHTML = `<div class="empty-state">Could not load results.</div>`;
    }
  }

  // Small helper since api.js doesn't expose a raw generic GET — use fetch
  // directly against the same base URL/auth token for these list endpoints.
  async function fetchAll(path) {
    const { access } = API.getTokens();
    const resp = await fetch(`${API.BASE_URL}${path}`, { headers: { Authorization: `Bearer ${access}` } });
    if (!resp.ok) return [];
    const data = await resp.json();
    return data.results || data;
  }

  function renderProductBlock(product, checks, violations, declarations) {
    const foundFields = new Set(declarations.map((d) => d.field_name));
    const fieldGrid = DECLARATION_FIELDS.map(([key, label]) => {
      const found = foundFields.has(key);
      return `<div class="field-status-item">
        <span class="fname">${label}</span>
        <span class="${found ? "status-icon-found" : "status-icon-missing"}">${found ? "✓ FOUND" : "✕ MISSING"}</span>
      </div>`;
    }).join("");

    const score = product.latest_compliance_score;
    const status = product.latest_compliance_status;

    const violationsHtml = violations.length
      ? violations.map((v) => `
        <div class="violation-row" data-violation-id="${v.id}">
          <div class="vf-field">
            <div>${UI.escapeHtml(v.field)}</div>
            <div class="vf-desc">${UI.escapeHtml(v.description).slice(0, 90)}</div>
          </div>
          ${UI.badge(v.severity)}
          ${UI.badge(v.human_review_status)}
        </div>
      `).join("")
      : `<div class="empty-state">No violations detected.</div>`;

    return `
      <div class="card product-block" data-product-id="${product.id}">
        <div class="product-title-row">
          <h2>${UI.escapeHtml(product.name || "Unnamed product")} ${product.brand ? `(${UI.escapeHtml(product.brand)})` : ""}</h2>
          ${status ? `<span class="score-pill">${score}/100 &nbsp; ${UI.badge(status)}</span>` : `<span class="text-muted">Not yet scanned</span>`}
        </div>
        <h2 style="font-size:13px;">Declaration Fields</h2>
        <div class="field-status-grid">${fieldGrid}</div>
        <h2 style="font-size:13px;">Violations (${violations.length})</h2>
        ${violationsHtml}
      </div>
    `;
  }

  function attachViolationClickHandlers() {
    document.querySelectorAll(".violation-row").forEach((row) => {
      row.addEventListener("click", () => openViolationPanel(parseInt(row.dataset.violationId, 10)));
    });
  }

  // ---- Violation detail panel ----
  const panel = document.getElementById("violation-panel");
  const backdrop = document.getElementById("panel-backdrop");
  document.getElementById("close-panel-btn").addEventListener("click", closePanel);
  backdrop.addEventListener("click", closePanel);

  function closePanel() {
    panel.classList.add("hidden");
    backdrop.classList.add("hidden");
  }

  async function openViolationPanel(violationId) {
    panel.classList.remove("hidden");
    backdrop.classList.remove("hidden");
    document.getElementById("violation-panel-content").innerHTML = "Loading…";

    const violation = await API.getViolation(violationId);
    const productEntry = cachedProducts[violation.product_id];
    const images = productEntry ? productEntry.product.images : [];

    const evidenceHtml = violation.evidence_items.map((ev, idx) => {
      const img = images.find((i) => i.id === ev.product_image);
      const imgUrl = img ? (img.processed_file || img.original_file) : null;
      return `
        <div class="evidence-block">
          <canvas id="ev-canvas-${idx}" width="400" height="300"></canvas>
          <div class="ocr-text">${UI.escapeHtml(ev.ocr_text_snapshot)}</div>
          <div class="text-muted" style="font-size:11px; margin-top:4px;">
            Confidence: ${ev.confidence !== null ? (ev.confidence * 100).toFixed(0) + "%" : "—"}
          </div>
          <div class="evidence-meta" hidden data-img="${imgUrl || ""}" data-bbox='${JSON.stringify(ev.bbox)}' data-canvas="ev-canvas-${idx}" data-w="${img ? img.width_px : 0}" data-h="${img ? img.height_px : 0}"></div>
        </div>
      `;
    }).join("") || `<div class="empty-state">No visual evidence attached.</div>`;

    const reviewStatus = violation.human_review_status;
    const canReview = user && (user.role === "ADMIN" || user.role === "REVIEWER");

    document.getElementById("violation-panel-content").innerHTML = `
      <h2 style="margin-top:8px;">${UI.escapeHtml(violation.field)}</h2>
      ${UI.badge(violation.severity)} ${UI.badge(reviewStatus)}
      <p style="margin-top:12px;">${UI.escapeHtml(violation.description)}</p>

      <div class="rule-box">
        <strong>Rule:</strong> ${UI.escapeHtml(violation.rule_id)} — ${UI.escapeHtml(violation.rule_title)}<br>
        <strong>Legal reference:</strong> ${UI.escapeHtml(violation.legal_reference)}<br>
        <strong>Recommended action:</strong> ${UI.escapeHtml(violation.recommended_action || "—")}
      </div>

      <h2 style="font-size:13px;">Evidence</h2>
      ${evidenceHtml}

      ${canReview ? `
      <h2 style="font-size:13px;">Officer Review</h2>
      <div class="review-actions">
        <button class="btn-primary" data-decision="ACCEPTED">Accept</button>
        <button class="btn-danger" data-decision="REJECTED">Reject</button>
        <button data-decision="FALSE_POSITIVE">False Positive</button>
      </div>
      <textarea id="review-remarks" placeholder="Remarks (optional)" style="margin-top:10px;"></textarea>
      ` : ""}
    `;

    // Draw bbox overlays after DOM insertion
    document.querySelectorAll("#violation-panel-content .evidence-meta").forEach((tag) => {
      const imgUrl = tag.dataset.img;
      const bbox = JSON.parse(tag.dataset.bbox || "[]");
      const canvasId = tag.dataset.canvas;
      const naturalW = parseInt(tag.dataset.w, 10) || 0;
      const naturalH = parseInt(tag.dataset.h, 10) || 0;
      if (imgUrl) drawEvidenceCanvas(canvasId, imgUrl, bbox, naturalW, naturalH);
    });

    if (canReview) {
      document.querySelectorAll("[data-decision]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const decision = btn.dataset.decision;
          const remarks = document.getElementById("review-remarks").value.trim();
          btn.disabled = true;
          try {
            await API.submitReview({ violation: violationId, decision, remarks });
            await init(); // refresh scores/badges
            closePanel();
          } catch (err) {
            alert("Could not submit review. It may already have been reviewed.");
            btn.disabled = false;
          }
        });
      });
    }
  }

  function drawEvidenceCanvas(canvasId, imgUrl, bbox, naturalW, naturalH) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    const img = new Image();
    img.crossOrigin = "anonymous";
    img.onload = () => {
      const w = naturalW || img.width, h = naturalH || img.height;
      canvas.width = 400;
      canvas.height = Math.round((h / w) * 400) || 300;
      const scale = canvas.width / w;
      ctx.drawImage(img, 0, 0, canvas.width, canvas.height);
      if (bbox && bbox.length === 4) {
        const [x1, y1, x2, y2] = bbox;
        ctx.strokeStyle = "#e02424";
        ctx.lineWidth = 3;
        ctx.strokeRect(x1 * scale, y1 * scale, (x2 - x1) * scale, (y2 - y1) * scale);
      }
    };
    img.onerror = () => { ctx.font = "12px sans-serif"; ctx.fillText("Could not load evidence image", 10, 20); };
    img.src = imgUrl.startsWith("http") ? imgUrl : `http://127.0.0.1:8000${imgUrl}`;
  }

  // ---- Generate report ----
  document.getElementById("generate-report-btn").addEventListener("click", async () => {
    const btn = document.getElementById("generate-report-btn");
    btn.disabled = true;
    btn.textContent = "Generating…";
    try {
      const report = await API.generateReport(inspectionId, "both");
      window.location.href = `reports.html?inspection=${inspectionId}&report=${report.id}`;
    } catch (err) {
      alert("Could not generate report.");
      btn.disabled = false;
      btn.textContent = "Generate Report";
    }
  });

  init();
})();
