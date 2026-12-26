// scanner.js



(function () {
  API.requireAuth();
  document.getElementById("app-shell").insertAdjacentHTML("afterbegin", UI.renderSidebar("inspection.html"));

  const params = new URLSearchParams(window.location.search);
  const inspectionId = params.get("inspection");
  document.getElementById("inspection-id-label").textContent = inspectionId || "—";

  if (!inspectionId) {
    document.querySelector(".main-content").innerHTML = `<div class="empty-state">No inspection selected. Start from <a href="inspection.html">New Inspection</a>.</div>`;
    return;
  }

  let productId = null;
  const pendingFiles = []; // { file, imageType }

  // ---- Source selector: e-commerce vs physical ----
  const sourceSelect = document.getElementById("p_source");
  const ecommerceFields = document.getElementById("ecommerce-fields");
  const uploadTitle = document.getElementById("upload-card-title");
  const uploadHint = document.getElementById("upload-card-hint");
  const dropzoneLabel = document.getElementById("dropzone-label");

  sourceSelect.addEventListener("change", () => {
    const isEcommerce = sourceSelect.value === "ECOMMERCE";
    ecommerceFields.style.display = isEcommerce ? "block" : "none";
    document.getElementById("p_imported").checked = isEcommerce ? document.getElementById("p_imported").checked : false;
    if (isEcommerce) {
      uploadTitle.textContent = "Upload Listing Screenshot(s)";
      uploadHint.textContent = "Upload screenshots of the product listing page (title, price, description panels). They're OCR-processed the same way as package photos.";
      dropzoneLabel.textContent = "🖥️ Drag & drop listing screenshots here, or click to browse";
    } else {
      uploadTitle.textContent = "Upload Product Images";
      uploadHint.textContent = "Drag in front/back/side/MRP photos of the physical package.";
      dropzoneLabel.textContent = "📷 Drag & drop images here, or click to browse";
    }
  });

  // ---- Step 1: create the product record ----
  document.getElementById("product-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = document.getElementById("create-product-btn");
    btn.disabled = true;
    btn.textContent = "Saving…";

    const isEcommerce = sourceSelect.value === "ECOMMERCE";
    const payload = {
      inspection: parseInt(inspectionId, 10),
      name: document.getElementById("p_name").value.trim(),
      brand: document.getElementById("p_brand").value.trim(),
      category: document.getElementById("p_category").value,
      batch_number: document.getElementById("p_batch").value.trim(),
      source: sourceSelect.value,
      is_imported: document.getElementById("p_imported").checked,
    };
    if (isEcommerce) {
      const filterValue = document.getElementById("p_ecom_filter").value;
      // "" (not yet verified) is sent as null so the backend rule correctly
      // reports REVIEW_REQUIRED rather than assuming compliant or non-compliant.
      payload.ecommerce_has_country_filter = filterValue === "" ? null : filterValue === "true";
    }

    try {
      const product = await API.createProduct(payload);
      productId = product.id;
      document.getElementById("product-form").querySelectorAll("input, select").forEach((el) => el.disabled = true);
      btn.textContent = "Saved ✓";
      document.getElementById("upload-card").style.display = "block";
    } catch (err) {
      btn.disabled = false;
      btn.textContent = "Save Product";
      alert("Could not save product. Please check the form.");
    }
  });

  // ---- Step 2: drag-and-drop / file picker ----
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("file-input");
  const grid = document.getElementById("thumbnail-grid");
  const startBtn = document.getElementById("start-analysis-btn");

  dropzone.addEventListener("click", () => fileInput.click());
  dropzone.addEventListener("dragover", (e) => { e.preventDefault(); dropzone.classList.add("dragover"); });
  dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    addFiles(e.dataTransfer.files);
  });
  fileInput.addEventListener("change", () => addFiles(fileInput.files));

    function addFiles(fileList) {
    Array.from(fileList).forEach((file) => {
      if (!file.type.startsWith("image/")) return;
      // First image of a scan defaults to FRONT (most inspections upload the
      // front panel first, and product-name extraction only ever looks at
      // FRONT-tagged images — defaulting everything to OTHER silently broke
      // product-name detection on every scan). Officer can still change it.
      const imageType = pendingFiles.length === 0 ? "FRONT" : "OTHER";
      pendingFiles.push({ file, imageType });
    });
    renderThumbnails();
  }

  function optionsHtml(selectedType) {
    const types = [
      ["FRONT", "Front"], ["BACK", "Back"], ["SIDE", "Side"],
      ["TOP_BOTTOM", "Top/Bottom"], ["MRP", "MRP sticker"], ["OTHER", "Other"],
    ];
    return types
      .map(([value, label]) => `<option value="${value}"${value === selectedType ? " selected" : ""}>${label}</option>`)
      .join("");
  }

  function renderThumbnails() {
    grid.innerHTML = "";
    pendingFiles.forEach((entry, idx) => {
      const url = URL.createObjectURL(entry.file);
      const div = document.createElement("div");
      div.className = "thumb-item";
      div.innerHTML = `
        <img src="${url}" alt="preview">
        <select data-idx="${idx}">
          ${optionsHtml(entry.imageType)}
        </select>
        <button type="button" class="remove-btn" data-idx="${idx}">Remove</button>
      `;
      grid.appendChild(div);
    });

    grid.querySelectorAll("select").forEach((sel) => {
      sel.addEventListener("change", (e) => {
        pendingFiles[parseInt(e.target.dataset.idx, 10)].imageType = e.target.value;
      });
    });
    grid.querySelectorAll(".remove-btn").forEach((btn) => {
      btn.addEventListener("click", (e) => {
        pendingFiles.splice(parseInt(e.target.dataset.idx, 10), 1);
        renderThumbnails();
      });
    });

    startBtn.disabled = pendingFiles.length === 0 || !productId;
  }

  // ---- Step 3: upload images, trigger scan, poll progress ----
  const STAGES = [
    ["UPLOADING", "Uploading images"],
    ["PREPROCESSING", "Preprocessing images"],
    ["DETECTING_TEXT", "Detecting text regions"],
    ["RUNNING_OCR", "Running OCR"],
    ["EXTRACTING_DECLARATIONS", "Extracting declarations"],
    ["APPLYING_RULES", "Applying legal rules"],
    ["DONE", "Compliance report ready"],
  ];

  startBtn.addEventListener("click", async () => {
    startBtn.disabled = true;
    document.getElementById("processing-card").style.display = "block";
    renderStepper("UPLOADING");

    try {
      for (const entry of pendingFiles) {
        const formData = new FormData();
        formData.append("original_file", entry.file);
        formData.append("image_type", entry.imageType);
        const refPx = document.getElementById("ref_px").value;
        const refMm = document.getElementById("ref_mm").value;
        if (refPx && refMm) {
          formData.append("reference_object_width_px", refPx);
          formData.append("reference_object_width_mm", refMm);
        }
        await API.uploadProductImage(productId, formData);
      }

      renderStepper("PREPROCESSING");
      const scan = await API.triggerScan(productId); // pipeline runs synchronously server-side

      renderStepper(scan.stage);
      if (scan.stage === "FAILED") {
        renderStepper("FAILED", scan.error_message);
        return;
      }

      setTimeout(() => {
        window.location.href = `results.html?inspection=${inspectionId}`;
      }, 900);
    } catch (err) {
      renderStepper("FAILED", "Upload or scan failed. Please try again.");
    }
  });

  function renderStepper(currentStage, errorMessage) {
    const currentIdx = STAGES.findIndex(([key]) => key === currentStage);
    const stepper = document.getElementById("stepper");
    stepper.innerHTML = STAGES.map(([key, label], idx) => {
      let cls = "step";
      let icon = idx + 1;
      if (currentStage === "FAILED" && idx === Math.max(currentIdx, 0)) {
        cls += " failed"; icon = "✕";
      } else if (idx < currentIdx || currentStage === "DONE") {
        cls += " done"; icon = "✓";
      } else if (idx === currentIdx) {
        cls += " active";
      }
      return `<div class="${cls}"><div class="dot">${icon}</div><div>${label}</div></div>`;
    }).join("");

    if (currentStage === "FAILED" && errorMessage) {
      stepper.insertAdjacentHTML("beforeend", `<div class="field-error" style="margin-top:10px;">${UI.escapeHtml(errorMessage)}</div>`);
    }
  }
})();
