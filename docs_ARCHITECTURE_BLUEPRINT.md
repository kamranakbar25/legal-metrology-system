# SIH 2026 — Legal Metrology Compliance System
## Complete Architecture & Implementation Blueprint

> **Regulatory note (verified Sept 2026):** The base law is the Legal Metrology (Packaged Commodities) Rules, 2011. Since late 2025 there have been several amendments you should encode as *versioned, dated rules*, not hardcoded logic:
> - **Second Amendment Rules, 2025** (G.S.R. 881(E), 2 Dec 2025, in force 1 Feb 2026) — inserts a proviso to Rule 26(a) exempting **pan masala** from that clause; also inserted provisos to Rule 2(h) and Rule 7(2)/(3) so that **medical device packages** follow the Medical Devices Rules, 2017 for declarations and numeral height instead of the LMPC Rules.
> - **Amendment Rules, 2026** (G.S.R. 128(E), 13 Feb 2026, in force 1 Jul 2026) — inserts **Rule 6(10A)**: e-commerce entities selling imported products must provide a searchable/sortable Country-of-Origin filter on listings.
> - There is also a Legal Metrology (General) amendment in March 2026 affecting Rules 16/21/21A and Schedule VIII (unrelated to packaged-commodity declarations but worth noting if your scope touches weighing instruments).
> Treat every legal rule in the engine as `{rule_text, source_notification, effective_date, superseded_by}` so amendments don't require code changes — see Section E. **Do not hardcode rule text from this document as final legal wording**; pull the authoritative text from https://doca.gov.in/lm-ebook/ at implementation time and have a reviewer sign off before go-live.

---

## A. System Architecture

**High-level flow:**

```
[Browser: HTML/CSS/Vanilla JS]
        │  REST/JSON (fetch)
        ▼
[Django REST Framework API layer]
        │
        ├─► accounts (auth/roles)
        ├─► inspections (case management)
        ├─► products (catalog + images)
        ├─► scanning (upload orchestration)
        ├─► ocr (OCR abstraction)
        ├─► compliance (declaration extraction + field normalization)
        ├─► rules (legal rule engine)
        ├─► evidence (crops, bboxes, audit trail)
        ├─► reports (PDF/DOCX generation)
        └─► dashboard (aggregation/analytics)
        │
        ▼
[PostgreSQL]   [Media storage: local disk /mnt or S3-compatible]   [Celery + Redis: async pipeline]
```

**Processing pipeline (async, Celery task chain per scan):**

`upload → preprocess (OpenCV) → detect text regions → OCR → field extraction (regex/fuzzy/NLP) → normalize → run rule engine → conflict detection across images → compute compliance score → persist Violation+Evidence rows → notify frontend (poll or WebSocket) → report on demand`

Each stage writes an audit row so a scan's full trace is reconstructable — critical for the "explainability" demo requirement.

**Why async matters:** OCR + CV on multiple high-res images per product will take seconds, not milliseconds. The frontend should submit a scan, get a `scan_id`, then poll `GET /api/scan/{id}/` for stage progress rather than blocking on one long request.

---

## B. Technology Stack

| Layer | Choice | Why |
|---|---|---|
| Frontend | HTML5 + CSS3 + Vanilla JS (fetch API, `<canvas>` for bbox overlay) | Constraint-mandated; no framework overhead, easy for judges to inspect source |
| Backend | Django + DRF | Batteries-included admin, ORM, auth, permissions — fast to build a compliant MVP |
| DB | PostgreSQL (prod), SQLite (dev) | JSONField support for OCR payloads, indexing for search |
| Async | Celery + Redis | Keeps upload requests fast; OCR/CV run in background workers |
| Image preprocessing | OpenCV (`opencv-python`) | Denoising, deskew, perspective correction, contrast — standard, well documented |
| OCR | **PaddleOCR** primary (good multi-script support incl. several Indic scripts, gives bbox + confidence natively) with a `TesseractService` fallback and a `MockOCRService` for offline demo/testing | Abstracted behind an `OCRService` interface so engines are swappable per Section 5 of your spec |
| Object/region detection | OpenCV contour/MSER for text regions in MVP; YOLO (Ultralytics) only if time allows for label-region localization | Avoid over-engineering the MVP — classical CV handles "find the text block" well enough for Phase 1 |
| Field extraction | Python `re`, `rapidfuzz` (fuzzy matching), light spaCy/regex NLP for address/date parsing | Deterministic, debuggable, no black-box ML for legal fields |
| PDF generation | `WeasyPrint` (HTML/CSS → PDF, fits your HTML-first skillset) or `reportlab` for tighter control | WeasyPrint lets you template reports in HTML/CSS, reusing frontend skills |
| DOCX export | `python-docx` | Simple structured export |
| Auth | DRF Token/JWT (`djangorestframework-simplejwt`) + Django's permission/group system for roles | Standard, well-supported RBAC |

**Explicitly not used in MVP:** YOLO training pipelines, custom OCR model training, deep NLP transformers — all deferred to Phase 3, since classical CV + rule-based NLP is faster to build, more explainable, and more defensible to judges than an undertrained custom model.

---

## C. Database ER Design (key entities)

```
User ─┬─< InspectorProfile
      └─ role: ADMIN | INSPECTOR | REVIEWER (Django Group or custom Role FK)

Inspection
 ├─ inspector (FK User)
 ├─ location, market_name, seller_name, date_time, notes
 └─< Product (1 inspection can log 1+ products)

Product
 ├─ inspection (FK)
 ├─ name, brand, category, batch_number
 └─< ProductImage

ProductImage
 ├─ product (FK)
 ├─ image_type: FRONT|BACK|SIDE|TOP|MRP|OTHER
 ├─ original_file, processed_file
 └─< OCRResult

OCRResult
 ├─ product_image (FK)
 ├─ engine, raw_text, confidence, bbox (JSON), language
 └─< ExtractedDeclaration (via linking, or ExtractedDeclaration references Product directly)

ExtractedDeclaration
 ├─ product (FK)
 ├─ field_name (choice: product_name, mrp, net_quantity, mfr_address, …)
 ├─ value_raw, value_normalized
 ├─ source_ocr_result (FK), confidence, bbox
 
LegalRule
 ├─ rule_id (e.g. LM-MRP-001), title, category, legal_reference
 ├─ notification_number, effective_date, superseded_by (self FK, nullable)
 ├─ condition_spec (JSON – applicability conditions)
 └─ severity_default

ComplianceCheck
 ├─ product (FK), rule (FK)
 ├─ status: COMPLIANT|NON_COMPLIANT|REVIEW_REQUIRED|NOT_APPLICABLE
 └─ confidence

Violation
 ├─ compliance_check (FK)
 ├─ field, description, severity, confidence
 ├─ recommended_action, human_review_status
 └─< Evidence

Evidence
 ├─ violation (FK)
 ├─ image (FK ProductImage), cropped_image, bbox, ocr_text_snapshot, timestamp

Review
 ├─ violation (FK), reviewer (FK User)
 ├─ decision: ACCEPTED|REJECTED|MODIFIED|FALSE_POSITIVE
 └─ remarks, timestamp

Report
 ├─ inspection (FK), generated_by, pdf_file, docx_file, generated_at

AuditLog
 ├─ actor (FK User, nullable for system), action, target_model, target_id, timestamp, meta (JSON)
```

Normalize: don't put OCR text or declarations directly on `Product` — keep them in child tables so multi-image conflict detection (Section 12) is a straightforward query (`ExtractedDeclaration.objects.filter(product=p, field_name='mrp')` → compare values across images).

---

## D. API Architecture (representative)

All endpoints under `/api/`, DRF `TokenAuthentication`/JWT, permission classes per role.

```
POST   /api/auth/login/                  → {token, user, role}
POST   /api/auth/logout/

POST   /api/inspections/                 → create inspection
GET    /api/inspections/                 → list (filter by inspector/date/status)
GET    /api/inspections/{id}/            → detail incl. products

POST   /api/inspections/{id}/products/   → add product to inspection
POST   /api/products/{id}/images/        → upload image(s) (multipart)

POST   /api/scan/                        → {product_id} → kicks off Celery chain, returns {scan_id, status:"QUEUED"}
GET    /api/scan/{scan_id}/              → {stage, progress_pct, status}  (poll target)

GET    /api/products/{id}/               → full extracted declarations + images
GET    /api/products/{id}/compliance/    → compliance checks + score + status

GET    /api/violations/                  → list (filter severity/status/product)
GET    /api/violations/{id}/             → detail incl. evidence + rule + bbox

POST   /api/reviews/                     → {violation_id, decision, remarks}
PATCH  /api/reviews/{id}/

GET    /api/dashboard/                   → aggregated metrics for dashboard.html

GET    /api/rules/                       → list rules (admin)
POST   /api/rules/                       → create/version a rule (admin)

POST   /api/reports/generate/            → {inspection_id} → {report_id}
GET    /api/reports/{id}/                → download PDF/DOCX
```

Example response shape (`GET /api/violations/{id}/`):
```json
{
  "violation_id": "V-2031",
  "rule_id": "LM-MRP-001",
  "field": "mrp",
  "severity": "HIGH",
  "confidence": "MEDIUM",
  "description": "MRP value could not be confirmed against a second image.",
  "status": "REVIEW_REQUIRED",
  "evidence": [
    {"image_url": "...", "bbox": [120,430,350,490], "ocr_text": "MRP ₹120.00", "confidence": 0.81}
  ],
  "legal_reference": "LMPC Rules 2011, Rule 6 / 18 (verify current text before display)",
  "recommended_action": "Manual verification of physical MRP sticker required."
}
```

---

## E. Legal Rule Engine Architecture

**Storage:** rules live in the DB (`LegalRule` model) *and* as versioned Python validator functions registered in a rule registry — DB holds the metadata/legal text/conditions, code holds the deterministic check logic. This gives you configurability (admins can toggle/adjust severity/applicability via `condition_spec`) without letting non-developers edit executable logic unsafely.

```
rules/
├── base.py            # BaseRule ABC: id, title, category, legal_reference,
│                       #   applies_to(product) -> bool, validate(product) -> RuleResult
├── declaration_rules.py
├── quantity_rules.py
├── mrp_rules.py
├── font_rules.py
├── date_rules.py
├── importer_rules.py
├── country_origin_rules.py
├── ecommerce_rules.py   # e.g. Rule 6(10A) country-of-origin filter check
└── engine.py            # loads active rules from DB, filters by applies_to(),
                          # runs validate(), aggregates RuleResults
```

`applies_to()` implements the conditionality your spec insists on — e.g. a `PanMasalaExemptionRule` skips Rule 26(a) checks when `product.category == 'pan_masala'` and `check_date >= 2026-02-01`; a `MedicalDeviceDeclarationRule` routes numeral-height checks to Medical Devices Rules, 2017 logic instead of standard Rule 7 when `product.category == 'medical_device'`.

`RuleResult`:
```python
{
  "rule_id": "LM-MRP-001",
  "status": "NON_COMPLIANT" | "COMPLIANT" | "REVIEW_REQUIRED" | "NOT_APPLICABLE",
  "severity": "HIGH",
  "confidence": "MEDIUM",
  "message": "...",
  "evidence_refs": [...]
}
```

Engine execution: for each active, applicable rule → `validate(product)` → persist `ComplianceCheck` → if `NON_COMPLIANT` or `REVIEW_REQUIRED`, create `Violation` + `Evidence`. Never let OCR confidence alone downgrade `NON_COMPLIANT`→`COMPLIANT`; low confidence should only ever push a result toward `REVIEW_REQUIRED`.

---

## F. OCR + Computer Vision Pipeline

1. **Preprocess (OpenCV):** store original untouched; on a copy — grayscale, denoise (`fastNlMeansDenoising`), adaptive threshold, deskew (Hough-line based rotation correction), optional perspective correction if 4 corners of the label are detectable.
2. **Region detection:** classical approach for MVP — MSER or contour-based text-region proposal, or just run OCR full-frame if PaddleOCR's built-in detector is used (it has its own DB-based text detector, so a separate YOLO step is often unnecessary for MVP).
3. **OCR:** `OCRService.extract(image) -> List[OCRResult{text, bbox, confidence, page_id}]`. Abstracted interface, PaddleOCR as default implementation, Tesseract/Mock as swappable alternates.
4. **Field extraction:** regex + keyword dictionaries per field (e.g. `MRP_PATTERNS = [r"M\.?R\.?P\.?", r"Maximum Retail Price"]`), `rapidfuzz` for OCR-noise-tolerant matching, proximity heuristics (value near label). Output populates `ExtractedDeclaration` rows with provenance back to the source `OCRResult` bbox.
5. **Normalization:** unit parsing (`200 g` → `{value:200, unit:'g'}`), currency parsing, date parsing across formats (MM/YYYY, Month YYYY).
6. **Font-size/readability (Phase 2):** measure bbox pixel height → only convert to physical mm if a reference scale is available (inspector-provided package dimension, or a reference object in frame); otherwise return `UNDETERMINED` with the exact message specified in your brief. Never assert a millimetre figure from an uncalibrated photo.
7. **Multi-image conflict detection:** group `ExtractedDeclaration` by `field_name` across a product's images; if normalized values differ beyond a tolerance (e.g. MRP mismatch, date mismatch), emit a `CONFLICT` finding requiring human review rather than auto-resolving.

---

## G. Project Folder Structure

```
backend/
  manage.py
  config/            settings, celery.py, urls.py
  accounts/          User, Role, InspectorProfile, auth views
  inspections/        Inspection model/views
  products/          Product, ProductImage
  scanning/          Scan orchestration, Celery tasks, progress tracking
  ocr/               OCRService interface + PaddleOCRService/TesseractService/MockOCRService
  compliance/         ExtractedDeclaration, normalization, ComplianceCheck
  rules/             rule classes + engine.py (per Section E)
  reports/           PDF/DOCX generation (WeasyPrint templates, python-docx)
  dashboard/         aggregation views/serializers
  evidence/          Evidence model, crop generation utils
  api/               DRF routers tying modules together, versioned URLs
  media/             uploaded originals/processed/crops (or S3 in prod)
  static/            admin/static assets

frontend/
  index.html  login.html  dashboard.html  inspection.html
  scanner.html  results.html  product.html  history.html  reports.html
  css/  base.css  dashboard.css  scanner.css  results.css
  js/   api.js  auth.js  dashboard.js  scanner.js  results.js  history.js
```

Keep `js/api.js` as the single fetch-wrapper module (auth headers, base URL, error handling) so every page's JS stays thin and business-logic-free, matching Section 25 of your spec.

---

## H. UI Screen Architecture

- **Login** — centered card, govt-style header/emblem placeholder, username/password, role badge shown post-login.
- **Dashboard** — stat cards (total inspections, compliant/non-compliant/review counts), a lightweight chart (Chart.js via CDN is the one exception worth taking, per your own note "lightweight JS charting library only if necessary"), recent-inspections table.
- **New Inspection** — form: location, market/store, seller, product category/name/brand/batch, notes.
- **Upload/Scan** — drag-and-drop zone, thumbnail grid with image-type tags (front/back/side/MRP), remove button, "Start Analysis" CTA.
- **Processing** — stepper UI reflecting the 7 pipeline stages with live polling of `/api/scan/{id}/`.
- **Compliance Result** — field status table (✓/✗/⚠), overall score + traffic-light status, violation list with severity badges.
- **Product Details** — full normalized declaration set with per-field source-image thumbnail.
- **Violation Details** — evidence panel: image with `<canvas>`-drawn bbox overlay, OCR text, rule text, confidence, recommended action, Accept/Reject/Modify controls (writes to `/api/reviews/`).
- **Inspection History** — searchable/filterable table (product, inspector, date range, status, severity).
- **Report Preview** — HTML preview matching the PDF template, download buttons (PDF/DOCX).
- **User Management (admin)** — CRUD on users/roles.
- **Rule Management (admin)** — list/edit `LegalRule` metadata, severity, applicability conditions, effective dates.

---

## I. SIH Demo Workflow (3–5 min)

1. **(30s)** Login as Inspector → Dashboard glance ("47 inspections this month, 12 flagged").
2. **(30s)** New Inspection → fill store/product info.
3. **(60s)** Scanner: drag in 3–4 prepared demo images (front/back/MRP) → watch the animated pipeline stepper run live.
4. **(60s)** Compliance Result: show mixed outcome — some ✓, a MISSING consumer-care violation, a CONFLICTING MRP across two images.
5. **(45s)** Click into the MRP conflict violation → bbox overlay on both images, OCR text side by side, rule LM-MRP-00x shown, confidence explained.
6. **(30s)** Reviewer accepts one finding, marks another false positive → audit trail updates live.
7. **(30s)** Generate PDF report on the spot → open it.
8. **(15s)** Close on the disclaimer line and the human-in-the-loop framing — "AI-assisted, not AI-decided."

Pre-stage the demo images so OCR runs fast/reliably on stage; have a `MockOCRService` fallback if venue wifi/OCR latency is a risk.

---

## J. MVP Implementation Roadmap

1. **Foundations (days 1–2):** Django project, models (Section C), auth/roles, DRF skeleton, Postgres/Docker setup.
2. **Upload + storage (day 2–3):** Inspection/Product/ProductImage CRUD + file upload/validation.
3. **OCR pipeline (day 3–5):** OCRService abstraction, PaddleOCR integration, Celery task chain, progress polling endpoint.
4. **Extraction + normalization (day 5–6):** regex/fuzzy field extractors, `ExtractedDeclaration` population.
5. **Rule engine (day 6–8):** `base.py`/`engine.py`, 6–8 core rules (MRP presence, net quantity presence, manufacturer/address presence, consumer care presence, date presence, basic conflict rule).
6. **Evidence + violation UI (day 8–9):** bbox overlay, evidence panel, review actions.
7. **Scoring + dashboard (day 9–10):** compliance score calc, dashboard aggregation API + charts.
8. **Reports (day 10–11):** WeasyPrint PDF template, DOCX export.
9. **History/search + polish (day 11–12):** filters, responsive CSS pass, demo data seeding (Section 31 examples).
10. **Rehearsal (day 12–13):** run the exact demo script end-to-end twice.

---

## K. Team Division (4–6 devs)

- **Dev 1 — Backend lead:** Django project setup, auth/roles, models, DRF wiring, deployment.
- **Dev 2 — CV/OCR engineer:** OpenCV preprocessing, OCRService + PaddleOCR integration, bbox pipeline.
- **Dev 3 — Rule engine / compliance logic:** rule classes, extraction/normalization, conflict detection, scoring.
- **Dev 4 — Frontend:** all HTML/CSS/JS pages, `api.js`, bbox canvas overlay, responsive design.
- **Dev 5 — Reports/dashboard/QA:** PDF/DOCX templates, dashboard aggregation, demo data, test scenarios, judge-question prep.
- **Dev 6 (if available) — DevOps/integration:** Celery/Redis, Docker Compose, CI, seed scripts, presentation deck.

---

## L. SIH Presentation Strategy

- **Innovation:** not "just OCR" — an explainable *compliance intelligence layer* that maps every AI finding to a specific, versioned legal rule with evidence.
- **Technical feasibility:** built entirely on mature, well-documented open-source components (Django, OpenCV, PaddleOCR); no dependency on training custom models.
- **Impact:** cuts manual inspection time, prioritizes high-risk products for physical follow-up, creates a searchable violation history across manufacturers/markets.
- **Scalability:** stateless API + async workers scale horizontally; modular rule engine scales to new categories/amendments without redeploys.
- **Security:** RBAC, audit logging, validated file uploads, never treats OCR output as trusted input.
- **AI component:** OCR + CV for perception, deterministic rules for legal judgment — explicitly *not* an LLM making legal calls.
- **Legal relevance:** rules versioned against actual gazette notifications (2011 Rules + 2025/2026 amendments), with human sign-off built into the workflow.
- **Why better than manual inspection:** consistency, evidence preservation, multi-image cross-checking a human inspector would rarely do by hand, and faster triage of large retail/e-commerce catalogs.

---

## M. Anticipated Judge Questions & Answers

**Q: How do you handle OCR errors, e.g. misreading ₹1200 as ₹120?**
A: Every extracted value carries a confidence score; below threshold it's routed to `REVIEW_REQUIRED`, never auto-flagged `NON_COMPLIANT`. Multi-image cross-checking also catches this — if front and MRP-sticker images disagree, it's flagged as a conflict for human review rather than resolved by the AI.

**Q: What if the officer disagrees with the AI?**
A: Every finding is editable — accept/reject/modify/false-positive, all logged in an audit trail (`Review` + `AuditLog` models). The system never auto-finalizes a violation; a human decision is always the record of truth for enforcement action.

**Q: How do you know your legal rules are correct and current?**
A: Rules are stored as versioned records with the source gazette notification and effective date (e.g. G.S.R. 881(E) for the pan-masala exemption effective 1 Feb 2026, G.S.R. 128(E) for the e-commerce country-of-origin rule effective 1 Jul 2026), not hardcoded into business logic. An admin/legal reviewer updates rule metadata when the law changes — no redeploy needed for most amendments.

**Q: Can this determine font size in millimetres from a phone photo?**
A: Only if a reference scale is available (known package dimension or reference object). Otherwise the system explicitly returns "could not reliably determine physical font size" rather than fabricating a measurement — we treat unsupported precision as a bigger risk than saying "undetermined."

**Q: How does this scale to millions of e-commerce listings?**
A: The async Celery architecture lets scan volume scale horizontally by adding workers; for e-commerce specifically, Phase 2 adds screenshot/structured-data ingestion, and rule 6(10A) compliance (country-of-origin filter presence) can be checked programmatically against the platform's listing metadata rather than per-image OCR.

**Q: Isn't this replacing legal metrology officers?**
A: No — it's explicitly framed and built as an assistive triage/evidence tool. Every screen carries the disclaimer that system output is preliminary and final determination rests with the competent authority; the workflow requires a human review step before any result is "final."

**Q: Why not use a single end-to-end deep learning model?**
A: Legal compliance decisions need to be explainable and auditable — a black-box model can't cite "which rule, which clause, which evidence." Splitting perception (OCR/CV, where ML is appropriate) from judgment (deterministic rule engine, where explainability is required) is the right architecture for a legal-enforcement context, and it's also far more buildable in a hackathon timeframe.

---

*Next step: tell me which module you want to build first (I'd suggest starting with `accounts` + `inspections` + `products` models and the DRF skeleton, since everything else depends on them), and we'll implement it module-by-module.*
