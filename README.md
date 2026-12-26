# Legal Metrology Compliance System

**AI-assisted inspection tool that checks packaged commodities against the Legal Metrology (Packaged Commodities) Rules, 2011.**
Built for **Smart India Hackathon 2026**.

An enforcement officer uploads photos of a package (or an e-commerce listing screenshot). The system preprocesses the images, reads the text with OCR, extracts the mandatory declarations (MRP, net quantity, manufacturer, dates, consumer care, country of origin, ...), runs them through a **deterministic, configurable rule engine**, and returns a compliance score, a list of violations with image evidence, and a downloadable PDF/DOCX report.

> **Disclaimer:** System-generated results are intended to assist inspection and preliminary compliance assessment. Final legal determination remains with the competent authority. This is a decision-support tool, not an autonomous legal decision-maker.

---

## Table of contents

1. [Problem statement](#1-problem-statement)
2. [Key features](#2-key-features)
3. [How it works](#3-how-it-works)
4. [Tech stack](#4-tech-stack)
5. [Project structure](#5-project-structure)
6. [Setup and run (step by step)](#6-setup-and-run-step-by-step)
7. [OCR engine modes (important)](#7-ocr-engine-modes-important)
8. [Configuration reference](#8-configuration-reference)
9. [Using the application](#9-using-the-application)
10. [Roles and permissions](#10-roles-and-permissions)
11. [Compliance engine in detail](#11-compliance-engine-in-detail)
12. [Legal basis](#12-legal-basis)
13. [REST API reference](#13-rest-api-reference)
14. [Database design](#14-database-design)
15. [Security](#15-security)
16. [Testing](#16-testing)
17. [Deployment](#17-deployment)
18. [Troubleshooting](#18-troubleshooting)
19. [Known limitations](#19-known-limitations)
20. [Roadmap](#20-roadmap)
21. [Team and license](#21-team-and-license)

---

## 1. Problem statement

Packaged commodities are sold across India through retail stores, supermarkets and e-commerce platforms. Under the **Legal Metrology Act, 2009** and the **Legal Metrology (Packaged Commodities) Rules, 2011**, every package must carry mandatory declarations in a prescribed format:

- Name and address of the manufacturer / packer / importer
- Net quantity
- Maximum Retail Price (MRP)
- Month and year of manufacture / packing / import
- Consumer care details
- Country of origin (for imported goods)
- Common / generic name of the product
- Readable, correctly sized and visible declarations

Manual inspection is slow, inconsistent and does not scale. Typical violations are missing declarations, wrong MRP presentation and unreadable or undersized text.

**Goal:** a software system that scans labels, package images and product listings, extracts and validates the mandatory declarations, flags non-compliance with evidence, and produces reports and dashboards for enforcement officials.

---

## 2. Key features

| Area | What the system does |
|---|---|
| **Image scanning** | Upload one or many images per product (front, back, side, MRP sticker). Drag and drop or file picker. |
| **Image preprocessing** | OpenCV pipeline: resize, denoise, contrast enhancement (CLAHE), sharpening, skew correction. The original image is never modified (evidence integrity). |
| **OCR abstraction** | Swappable engines behind one interface: `MockOCRService` (demo), `TesseractService`, `PaddleOCRService`. Every result keeps text, bounding box and confidence. |
| **Declaration extraction** | Regex + keyword + fuzzy matching (rapidfuzz) for 16 declaration fields. English plus best-effort Hindi and Punjabi keywords. |
| **Rule engine** | 12 versioned legal rules stored in the database. Rules are conditional (category, imported, e-commerce, effective date). |
| **Conflict detection** | Compares the same field across different images (for example MRP on the front vs on the sticker) and asks for human review instead of guessing. |
| **Font-size / readability** | Converts OCR box height to millimetres **only if** the inspector supplies a reference scale; otherwise reports "undetermined". It never invents a measurement. |
| **Placement / visibility** | Flags mandatory declarations whose bounding box touches the image edge (possibly cut off). |
| **E-commerce listings** | Source type `ECOMMERCE`: listing screenshots go through the same OCR pipeline; Rule 6(10A) country-of-origin filter check; date declaration correctly exempted under Rule 6(10). |
| **Explainable scoring** | Score starts at 100 and loses points per violation by severity. Every deduction is traceable to a violation. |
| **Visual evidence** | Click a violation to see the image with the exact region highlighted, the OCR text, confidence, rule ID and legal reference. |
| **Human in the loop** | Reviewers accept, reject, or mark violations as false positives. Rejected and false-positive findings stop counting against the score. Every decision is audit-logged. |
| **Reports** | Professional PDF and editable DOCX reports with checks, violations, extracted declarations and disclaimer. |
| **Dashboard** | Totals, compliance breakdown chart (with axes), recent inspections, most common violation fields. |
| **Repository and search** | Inspection history, product repository with search/filter, report library. |
| **Role-based access** | Admin, Inspector and Reviewer with server-side enforcement and JWT authentication. |
| **Async processing** | Optional Celery + Redis for background scanning; synchronous mode by default for easy local use. |

---

## 3. How it works

```mermaid
flowchart LR
    A["Image upload"] --> B["Preprocessing (OpenCV)"]
    B --> C["OCR (text + bbox + confidence)"]
    C --> D["Field extraction and normalization"]
    D --> E["Rule engine + conflict detection"]
    E --> F["Score, violations, evidence"]
    F --> G["PDF / DOCX report and dashboard"]
```

**Design principle:** AI/OCR is used only for *perception* (finding and reading text). Every *legal judgment* is made by a deterministic rule engine, so each finding can be traced to a specific rule, a legal reference and the exact image region that caused it. Low-confidence or ambiguous results become **REVIEW_REQUIRED**, never an automatic violation.

### Scan pipeline stages

A scan moves through these stages (shown as a progress stepper in the UI):

`QUEUED` → `PREPROCESSING` → `DETECTING_TEXT` → `RUNNING_OCR` → `EXTRACTING_DECLARATIONS` → `APPLYING_RULES` → `DONE` (or `FAILED` with an error message).

### Confidence handling

| OCR confidence | Band | Effect |
|---|---|---|
| 0.85 and above | HIGH | Result is used normally |
| 0.60 to 0.85 | MEDIUM | Result is used normally |
| below 0.60 | LOW | The check becomes `REVIEW_REQUIRED` instead of a violation |

---

## 4. Tech stack

| Layer | Technology |
|---|---|
| Frontend | HTML5, CSS3, **vanilla JavaScript only** (no framework, no build step) |
| Backend | Python, Django 5.0, Django REST Framework |
| Auth | JWT (`djangorestframework-simplejwt`) with refresh and token blacklist on logout |
| Database | SQLite for local development, PostgreSQL for production |
| Computer vision | OpenCV (headless), NumPy, Pillow |
| OCR | Mock (default), Tesseract via `pytesseract`, PaddleOCR (optional) |
| Matching | `rapidfuzz` for fuzzy keyword matching |
| Reports | `xhtml2pdf` (PDF, pure Python, no native libraries), `python-docx` (DOCX) |
| Async | Celery + Redis (optional) |
| Config | `python-decouple` reading a `.env` file |

---

## 5. Project structure

```
.
├── backend/
│   ├── manage.py
│   ├── requirements.txt
│   ├── .env.example               # copy to .env
│   ├── Dockerfile
│   ├── config/                    # settings, urls, celery, wsgi/asgi
│   ├── accounts/                  # User (roles), InspectorProfile, AuditLog, permissions, auth views
│   ├── inspections/               # Inspection (one field visit)
│   ├── products/                  # Product, ProductImage (original + processed), upload validation
│   ├── scanning/                  # Scan job model, preprocessing.py, tasks.py (pipeline), views
│   ├── ocr/                       # OCRResult model, services.py (Mock/Tesseract/Paddle)
│   ├── compliance/                # ExtractedDeclaration, ComplianceCheck, extraction.py
│   ├── rules/                     # LegalRule model, rule classes, engine, conflict, scoring, seed_rules
│   │   ├── base.py                # BaseRule + RuleResult + applicability (condition_spec)
│   │   ├── declaration_rules.py   # product name, manufacturer/packer/importer, consumer care
│   │   ├── quantity_rules.py      # net quantity
│   │   ├── mrp_rules.py           # MRP
│   │   ├── date_rules.py          # manufacturing / packing date
│   │   ├── country_origin_rules.py# country of origin + e-commerce filter rule
│   │   ├── font_rules.py          # font size / readability
│   │   ├── placement_rules.py     # placement / visibility
│   │   ├── conflict.py            # multi-image consistency
│   │   ├── scoring.py             # explainable score and status
│   │   ├── engine.py              # runs all active rules and stores results
│   │   └── management/commands/seed_rules.py
│   ├── evidence/                  # Violation, Evidence, Review
│   ├── reports/                   # Report model, services.py (PDF/DOCX), template, download view
│   ├── dashboard/                 # aggregation API (no models)
│   └── api/                       # central URL router
├── frontend/
│   ├── index.html  login.html  dashboard.html  inspection.html  scanner.html
│   ├── results.html  history.html  products.html  reports.html  users.html  rules.html
│   ├── css/  base.css  dashboard.css  scanner.css  results.css
│   └── js/   api.js  auth.js  dashboard.js  scanner.js  results.js  history.js  products.js  reports.js
├── tests/                         # smoke / browser / celery verification scripts
├── docker-compose.yml
├── DEPLOYMENT.md
├── docs_ARCHITECTURE_BLUEPRINT.md # full architecture and design document
└── README.md
```

---

## 6. Setup and run (step by step)

### 6.1 Prerequisites

- **Python 3.10 to 3.13** (3.12 or 3.13 recommended). Very new versions such as 3.14 may not have prebuilt wheels for OpenCV/Pillow yet.
- **pip**
- A modern browser (Chrome, Edge, Firefox)
- Optional: Redis (only for async scanning), Tesseract (only for real OCR)

### 6.2 Get the code

```bash
git clone https://github.com/<your-username>/<your-repo>.git
cd <your-repo>
```

### 6.3 Backend

**Windows (PowerShell)**

```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1        # if blocked: Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
pip install -r requirements.txt
copy .env.example .env
```

**macOS / Linux**

```bash
cd backend
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `backend/.env`. At minimum set a real secret key and allow the frontend origin:

```
DJANGO_SECRET_KEY=<paste a generated key>
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
CORS_ALLOWED_ORIGINS=http://127.0.0.1:5500,http://localhost:5500
```

Generate a secret key:

```bash
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Create the database, load the legal rules and create demo users (**run this once**):

```bash
python manage.py migrate
python manage.py seed_rules
python manage.py shell -c "
from django.contrib.auth import get_user_model
U = get_user_model()
U.objects.create_user(username='inspector1', password='testpass123', role='INSPECTOR')
U.objects.create_user(username='admin1', password='testpass123', role='ADMIN', is_staff=True, is_superuser=True)
U.objects.create_user(username='reviewer1', password='testpass123', role='REVIEWER')
"
```

Start the API:

```bash
python manage.py runserver
```

Check it: open http://127.0.0.1:8000/api/health/ and you should see `{"status": "ok", ...}`.

### 6.4 Frontend

In a **second terminal**:

```bash
cd frontend
python -m http.server 5500
```

Open **http://127.0.0.1:5500/login.html**.

> Use `127.0.0.1` consistently in the browser. The frontend talks to `http://127.0.0.1:8000/api` by default (see `frontend/js/api.js`). If your backend runs elsewhere, set `window.API_BASE_URL` before `api.js` loads.

### 6.5 Demo accounts

| Username | Password | Role |
|---|---|---|
| `inspector1` | `testpass123` | Inspector |
| `admin1` | `testpass123` | Admin |
| `reviewer1` | `testpass123` | Reviewer |

**Change or delete these before any real deployment.**

### 6.6 Running again later

You only need the two run commands. Do **not** repeat `migrate`, `seed_rules` or user creation (data is kept in `db.sqlite3`; creating the same users again fails with `UNIQUE constraint failed`).

```bash
# terminal 1
cd backend && python manage.py runserver
# terminal 2
cd frontend && python -m http.server 5500
```

### 6.7 Optional: asynchronous scanning with Celery

By default scans run inside the request (`SCAN_RUN_SYNC=True`), which needs nothing extra. For background processing:

```bash
# terminal 1: Redis
redis-server
# terminal 2: worker
cd backend && SCAN_RUN_SYNC=False celery -A config worker --loglevel=info
# terminal 3: API
cd backend && SCAN_RUN_SYNC=False python manage.py runserver
```

On Windows PowerShell, set the variable first: `$env:SCAN_RUN_SYNC="False"`, and run the worker with `-P solo`.
With this mode, `POST /api/scan/` returns `QUEUED` immediately and the UI polls `GET /api/scan/{id}/`.

---

## 7. OCR engine modes (important)

The OCR engine is selected by the `OCR_ENGINE` setting. **The default is `MOCK`.**

| Engine | What it does | When to use it |
|---|---|---|
| `MOCK` (default) | Returns the **same fixed sample label text** for every image, regardless of what the photo contains. | Demos, UI work, running the full pipeline with zero extra installs. |
| `TESSERACT` | Real OCR with Tesseract. | Real photos on a normal laptop. Most practical real option. |
| `PADDLEOCR` | Real OCR with PaddleOCR. | If you can install it and download its models. |

> In `MOCK` mode the compliance result does **not** come from your photo. That is intentional for a demo, but be clear about it when presenting. Switch to a real engine for genuine scans.

### Enabling real OCR with Tesseract

1. Install the Tesseract binary (Windows: the UB Mannheim installer) and add its folder to `PATH`.
2. `pip install pytesseract`
3. In `backend/config/settings.py`, add:
   ```python
   OCR_ENGINE = config("OCR_ENGINE", default="MOCK")
   ```
4. In `backend/.env`, add:
   ```
   OCR_ENGINE=TESSERACT
   ```
5. Restart the backend.

### Enabling PaddleOCR

`pip install paddleocr paddlepaddle`, then `OCR_ENGINE=PADDLEOCR`. PaddleOCR downloads model files on first use from external model hosts. In restricted networks this download fails even though the package imports fine. Pre-download the models on a machine with internet access if needed.

> Tesseract and PaddleOCR paths were implemented against the shared `OCRService` interface and verified up to engine construction; end-to-end accuracy on real packaging photos depends on image quality and should be evaluated on your own sample images.

---

## 8. Configuration reference

All values are read from `backend/.env` (via `python-decouple`) with safe local defaults.

| Variable | Default | Purpose |
|---|---|---|
| `DJANGO_SECRET_KEY` | insecure dev key | Cryptographic signing. **Always set your own.** |
| `DJANGO_DEBUG` | `True` | Keep `True` for local use. With `False`, the dev server stops serving uploaded media and report previews. |
| `DJANGO_ALLOWED_HOSTS` | `localhost,127.0.0.1` | Allowed `Host` headers |
| `DB_ENGINE` | SQLite | Set to `django.db.backends.postgresql` for PostgreSQL |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | empty | PostgreSQL connection |
| `CORS_ALLOWED_ORIGINS` | `http://localhost:8080,http://127.0.0.1:8080` | Which frontend origins may call the API. Must include the port you serve the frontend on. |
| `SCAN_RUN_SYNC` | `True` | `True`: scan inside the request. `False`: enqueue to Celery. |
| `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND` | `redis://localhost:6379/0` | Celery/Redis |
| `OCR_ENGINE` | `MOCK` (after you add the settings line, see section 7) | `MOCK`, `TESSERACT`, `PADDLEOCR` |

Upload limits (in `settings.py`): maximum 10 MB per image; allowed types `image/jpeg`, `image/png`, `image/webp`. To accept AVIF (common on newer phones), add `"image/avif"` to `ALLOWED_IMAGE_CONTENT_TYPES`, `pip install pillow-avif-plugin`, and add `import pillow_avif` at the top of `settings.py`.

---

## 9. Using the application

### Typical inspector workflow

1. **Log in** as an inspector.
2. **New Inspection:** enter date/time, location, market/store and seller. Save.
3. **Scan Product** (opens automatically):
   - Choose the source: *Physical inspection* or *E-commerce listing*.
   - Enter product name (optional, it can be inferred), brand, category, batch number, and whether it is imported.
   - For e-commerce, set whether the listing provides a country-of-origin filter (Yes / No / Not yet verified).
   - Click **Save Product**.
4. **Upload images:** drag and drop or browse. Tag each image (Front, Back, Side, Top/Bottom, MRP sticker, Other). Tag the front label as **Front**, because the product-name inference only uses Front images.
5. Optional: open **Advanced** and enter a reference scale (pixel width and real millimetre width of a ruler or coin visible in the photo) to enable font-size measurement.
6. Click **Start Analysis** and watch the stage stepper.
7. **Compliance Result** page shows the score, status, which declaration fields were found or missing, and the list of violations.
8. **Click a violation** to open the evidence panel: highlighted image region, OCR text, confidence, rule ID, legal reference and recommended action.
9. **Reviewer / Admin** can Accept, Reject or mark **False Positive** (with remarks). Dismissed findings stop reducing the score.
10. **Generate Report** and then download **PDF** or **DOCX** from the Reports page.

### Pages

| Page | Purpose |
|---|---|
| `login.html` | Sign in |
| `dashboard.html` | Totals, compliance breakdown chart, recent inspections, common violation fields |
| `inspection.html` | Create an inspection |
| `scanner.html` | Add a product, upload images, run analysis |
| `results.html` | Compliance result, violations, evidence panel, review actions, generate report |
| `history.html` | Search and filter past inspections |
| `products.html` | Product repository with search, category and source filters |
| `reports.html` | Report library; single report preview and download |
| `users.html` | User management (Admin) |
| `rules.html` | Legal rule list and enable/disable (Admin) |

### Reading the score

- Start at **100**.
- Deductions per active violation: **CRITICAL 30, HIGH 15, MEDIUM 8, LOW 3, REVIEW_REQUIRED 4**.
- Violations marked *Rejected* or *False Positive* are ignored.
- Status from the final score:

| Score | Status |
|---|---|
| 90 to 100 | 🟢 COMPLIANT |
| 70 to 89 | 🟡 REVIEW_REQUIRED |
| below 70 | 🔴 NON_COMPLIANT |

The score is a **prioritization indicator**, not a legal verdict.

---

## 10. Roles and permissions

| Capability | Inspector | Reviewer | Admin |
|---|:-:|:-:|:-:|
| Create inspections, products, upload images, run scans | ✅ | ❌ | ✅ |
| View inspections / products / violations | Own only | All | All |
| Edit an extracted declaration (manual correction) | ✅ | ❌ | ✅ |
| Accept / reject / false-positive a violation | ❌ | ✅ | ✅ |
| Generate and download reports | ✅ | ✅ | ✅ |
| View dashboard | Own data | All | All |
| Manage users | ❌ | ❌ | ✅ |
| Enable/disable/edit legal rules | ❌ | ❌ | ✅ |

Permissions are enforced on the server; hiding menu items in the UI is only a convenience.

---

## 11. Compliance engine in detail

### Rule structure

Each legal rule has two parts:

- **Metadata in the database** (`LegalRule`): rule ID, title, category, default severity, legal text summary, legal reference, notification number, effective date, `superseded_by`, `condition_spec`, active flag. Editable from the Rule Management page.
- **Check logic in Python** (a `BaseRule` subclass): the actual pass/fail decision. It is deliberately **not** editable from the UI so a legal outcome can never be changed by editing a text field.

### Seeded rules

| Rule ID | Checks | Applies when |
|---|---|---|
| `LM-DECL-001` | Product / generic name declared | always |
| `LM-MFR-001` | Manufacturer / packer / importer name and address | always |
| `LM-CC-001` | Consumer care phone / email | always |
| `LM-QTY-001` | Net quantity present, parseable, valid unit | always |
| `LM-MRP-001` | MRP present, parseable, plausible range | always |
| `LM-DATE-001` | Manufacturing or packing date present and plausible | not for e-commerce listings (Rule 6(10)) |
| `LM-COO-001` | Country of origin | imported products |
| `LM-FONT-001` | Declared text height vs minimum (needs reference scale) | always; "undetermined" without scale |
| `LM-PLACE-001` | Declaration bounding box touching the image edge | always |
| `LM-ECOM-COO-001` | E-commerce listing has searchable/sortable country-of-origin filter (Rule 6(10A), original text) | e-commerce + imported, 1 Jul 2026 up to 1 Jul 2027 |
| `LM-ECOM-COO-002` | Same check under the substituted, broader text | e-commerce + imported, from 1 Jul 2027 |
| `LM-CONFLICT-001` | Cross-image consistency | multi-image products |

### Conditional applicability (`condition_spec`)

A rule's JSON `condition_spec` controls when it runs. Supported keys:

`category_in`, `category_not_in`, `is_imported`, `source_in`, `source_not_in`, `effective_from`, `effective_until`.

Example: `{"source_in": ["ECOMMERCE"], "is_imported": true, "effective_from": "2026-07-01", "effective_until": "2027-07-01"}`.

When a later amendment replaces a rule, add a new rule row with the new dates and link the old one through `superseded_by`. No code change is needed when only the text or dates change.

### Statuses of a single check

`COMPLIANT`, `NON_COMPLIANT`, `REVIEW_REQUIRED`, `NOT_APPLICABLE`. A rule that raises an unexpected exception is downgraded to `REVIEW_REQUIRED` so one bad rule never crashes a scan.

### Extraction

16 declaration fields: product name, generic name, manufacturer / packer / importer name and address, net quantity, MRP, manufacturing / packing / import date, consumer care, country of origin, batch number.

Normalization examples: `Rs. 45.00` becomes `₹45.00`; `200 gm` becomes `200 g`; `Mar 2026` and `03/2026` become an ISO date; phone numbers and emails are pulled out of consumer-care lines.

Product name has no reliable keyword on real packs, so it is **inferred** as the topmost qualifying text line on a **Front** image, with confidence reduced by 25 percent and marked `HEURISTIC`.

### Conflict detection

For MRP, net quantity, product name, manufacturer, manufacturing date, batch number and country of origin, values from **different images** are compared (numeric tolerance 0.01 for MRP and quantity). A mismatch creates a `REVIEW_REQUIRED` finding with both image regions as evidence. The system never decides which value is correct.

### Font-size analysis

`height_mm = bbox_height_px / (reference_width_px / reference_width_mm)`.
Without a reference scale the result is `REVIEW_REQUIRED` with the message *"Could not reliably determine physical font size from the provided image."* The minimum height is a configurable placeholder (1.0 mm) in the rule's `condition_spec`.

---

## 12. Legal basis

Rules were modeled from the Legal Metrology (Packaged Commodities) Rules, 2011 and the amendments reviewed during development:

| Provision | Used for |
|---|---|
| Rule 6(1)(a) | Name and address of manufacturer / packer / importer |
| Rule 6(1)(b) | Common or generic name |
| Rule 6(1)(d) | Month and year of manufacture / pre-packing / import |
| Rule 6(2) | Consumer care details (as substituted, effective 1.1.2016) |
| Rule 6(3) | MRP revision stickers may only reduce, never raise, the MRP |
| Rule 6(10) | E-commerce listings must show Rule 6(1) declarations except month/year of manufacture |
| Rule 6(10A) | Country-of-origin filter for imported products on e-commerce platforms: G.S.R. 128(E) (effective 1 Jul 2026), substituted by G.S.R. 312(E) (effective 1 Jul 2027) |
| G.S.R. 881(E) | Pan masala and medical-device related changes (documented pattern, not yet wired to a rule) |

> **Verify before real use.** The `legal_text_summary` fields are working summaries, not authoritative wording. Some sub-clause letters (MRP, net quantity, country of origin) were not verified to letter level. Always confirm against the official gazette notifications and https://doca.gov.in/lm-ebook/ .

---

## 13. REST API reference

Base URL: `http://127.0.0.1:8000/api`. All endpoints except login, refresh and health require the header `Authorization: Bearer <access_token>`. Lists are paginated (20 per page, `?page=`).

### Auth

| Method | Endpoint | Description |
|---|---|---|
| POST | `/auth/login/` | Body `{username, password}`. Returns `access`, `refresh`, `user`. |
| POST | `/auth/refresh/` | Body `{refresh}`. Returns a new `access`. |
| POST | `/auth/logout/` | Body `{refresh}`. Blacklists the refresh token. |
| GET | `/auth/me/` | Current user |

### Core resources

| Method | Endpoint | Description |
|---|---|---|
| GET, POST | `/inspections/` | List (own for inspectors) / create |
| GET, PATCH, DELETE | `/inspections/{id}/` | Detail |
| GET, POST | `/products/` | List (`?inspection=`, `?category=`, `?source=`, `?search=`) / create |
| GET, PATCH | `/products/{id}/` | Detail incl. images, latest score and status |
| POST | `/products/{id}/images/` | Multipart upload: `original_file`, `image_type`, optional `reference_object_width_px`, `reference_object_width_mm` |
| POST | `/scan/` | Body `{product_id}`. Runs or queues the pipeline. |
| GET | `/scan/{id}/` | Scan stage and progress |
| GET | `/declarations/` | Extracted declarations (`?product=`) |
| PATCH | `/declarations/{id}/` | Manual correction of a value (marks it edited) |
| GET | `/compliance-checks/` | Per-rule results (`?product=`) |
| GET | `/violations/` | List (`?product=`, `?inspection=`, `?severity=`, `?human_review_status=`) |
| GET | `/violations/{id}/` | Detail with evidence items, rule, legal reference |
| POST, PATCH | `/reviews/` , `/reviews/{id}/` | Accept / reject / false positive (Reviewer, Admin) |

### Reports, dashboard, admin

| Method | Endpoint | Description |
|---|---|---|
| POST | `/reports/generate/` | Body `{inspection_id, format: "pdf" \| "docx" \| "both"}` |
| GET | `/reports/` , `/reports/{id}/` | Report metadata |
| GET | `/reports/{id}/download/{pdf\|docx}/` | File download (attachment) |
| GET | `/dashboard/` | Aggregated metrics |
| GET, POST, PATCH | `/rules/` , `/rules/{id}/` | Legal rules (write: Admin) |
| GET, POST | `/users/` | User management (Admin) |
| GET | `/health/` | Liveness check |

Example:

```bash
TOKEN=$(curl -s -X POST http://127.0.0.1:8000/api/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"username":"inspector1","password":"testpass123"}' | python -c "import sys,json; print(json.load(sys.stdin)['access'])")

curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/dashboard/
```

---

## 14. Database design

Normalized schema (no single "giant product table").

| Model | App | Purpose |
|---|---|---|
| `User` | accounts | Custom user with `role` (ADMIN / INSPECTOR / REVIEWER) |
| `InspectorProfile` | accounts | Badge number, jurisdiction, designation |
| `AuditLog` | accounts | Append-only trail: login, logout, scan, review, report generated |
| `Inspection` | inspections | One field visit (location, market, seller, status) |
| `Product` | products | Item under inspection (category, imported flag, source, e-commerce filter flag) |
| `ProductImage` | products | Original and processed file, dimensions, optional reference scale |
| `Scan` | scanning | Pipeline job: stage, progress, error |
| `OCRResult` | ocr | Text, bounding box, confidence, engine, language per line |
| `ExtractedDeclaration` | compliance | Normalized field with source OCR line, confidence, edit flag |
| `ComplianceCheck` | compliance | Result of one rule on one product |
| `LegalRule` | rules | Versioned rule metadata and applicability |
| `Violation` | evidence | Finding with severity, confidence, recommended action, review status |
| `Evidence` | evidence | Image, bounding box, OCR snapshot for a violation |
| `Review` | evidence | Human decision on a violation |
| `Report` | reports | Generated PDF / DOCX files |

---

## 15. Security

- Passwords hashed with Django's default PBKDF2; JWT access tokens with refresh and blacklist on logout.
- Role-based permissions enforced server-side on every endpoint; inspectors only see their own inspections.
- Upload validation: image type and size limits.
- OCR output is treated as untrusted input: values are normalized, parsed and range-checked before use, and rendered to the page with HTML escaping.
- All state-changing actions of interest write to `AuditLog` with the client IP.
- Secrets and environment settings live in `.env` (never committed; see `.gitignore`).
- CORS is an explicit allow-list.

**Before a real deployment:** set `DJANGO_DEBUG=False`, a strong `DJANGO_SECRET_KEY`, real `ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS`, serve over HTTPS, use PostgreSQL and managed Redis, serve media and static files from Nginx or object storage, remove the demo accounts and the demo-credentials hint on the login page, and add backups and error monitoring. See `DEPLOYMENT.md`.

---

## 16. Testing

Verification scripts live in `tests/` (see `tests/README.md` for requirements):

| Script | What it verifies |
|---|---|
| `api_smoke_test.py` | Full HTTP flow: login, inspection, product, upload, scan, violations, review, dashboard, report generation, 403 enforcement |
| `browser_integration_test.py` | The same flow through the real UI with Playwright: forms, file picker, stepper, evidence panel, report page, role-based sidebar |
| `celery_integration_test.py` | With Redis and a worker running, `/api/scan/` returns `QUEUED` and a separate process completes the scan |

Run an API smoke test (backend running, demo users created):

```bash
pip install requests opencv-python-headless numpy
python tests/api_smoke_test.py
```

> These scripts assume a fresh database with the demo users, and the default `MOCK` OCR engine (their expected results come from its fixed sample text).

---

## 17. Deployment

`docker-compose.yml` defines PostgreSQL, Redis, the Django API (Gunicorn), a Celery worker and an Nginx container serving the frontend. See **`DEPLOYMENT.md`** for environments, scaling notes, and the production checklist.

```bash
cp backend/.env.example backend/.env
docker compose up --build
```

The Docker files are written to the standard spec and syntax-validated but were **not build-tested** in the environment this project was developed in. Run them once yourself before relying on them. For the Docker setup, include `http://localhost:8080` in `CORS_ALLOWED_ORIGINS`.

---

## 18. Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `ModuleNotFoundError: No module named 'django'` | You are using a different Python than the one you installed packages into. Activate the venv, or use the same interpreter you ran `pip install` with. On Windows `py` and `python` can be different interpreters. |
| `source` is not recognized (PowerShell) | `source` is for macOS/Linux. Use `.\venv\Scripts\Activate.ps1`. |
| Frontend shows 404 or blank | The static server was started in the wrong folder. Run `python -m http.server` **inside `frontend/`** and open `/login.html`. |
| `WinError 10013` when starting the static server | Windows reserved that port. Use another port (`5500`, `9000`) and add it to `CORS_ALLOWED_ORIGINS`. |
| Login fails, console shows a CORS error | The frontend origin is missing from `CORS_ALLOWED_ORIGINS` in `backend/.env`, or the backend was not restarted after editing `.env`. |
| `.env` not found | Only `.env.example` ships. Create it: `copy .env.example .env`. |
| Upload returns 400 `Unsupported image type: image/avif` | See the AVIF steps in section 8. Or convert the photo to JPG/PNG. |
| Scan fails with "Could not read image" for AVIF | OpenCV cannot read AVIF. `load_image` in `scanning/preprocessing.py` should fall back to Pillow when `cv2.imread` returns `None`, with `pillow-avif-plugin` installed. |
| `UNIQUE constraint failed: accounts_user.username` | The demo users already exist. Skip the user-creation command. |
| Every scan shows the same fields regardless of the photo | You are on `OCR_ENGINE=MOCK` (the default). See section 7. |
| PDF/DOCX download opens a blank tab | Use the **Download** buttons on the report page. They fetch the file with your login token. A plain link to the file cannot send the token. |
| Uploaded images or PDF preview do not show | `DJANGO_DEBUG` must be `True` when using the built-in dev server. |
| `database is locked` | The project folder is inside OneDrive and sync is locking `db.sqlite3`. Move the project outside OneDrive. |
| `redis` connection errors | Only matters when `SCAN_RUN_SYNC=False`. Start Redis or keep sync mode. |

---

## 19. Known limitations

Stated plainly so nobody is surprised during a demo or review:

- **Default OCR is a mock.** Real extraction needs Tesseract or PaddleOCR (section 7), and its accuracy on real packaging photos has not been benchmarked here.
- **Font-size threshold is a placeholder** (single 1.0 mm value). The tiered, package-size-based minimum heights from the Rules are not yet encoded. The measurement mechanism itself (reference-scale calibration) is implemented.
- **Legal text is summarized**, not authoritative; some sub-clause letters were not verified (section 12).
- **Hindi and Punjabi keywords** are best-effort and not linguistically reviewed. Only keyword matching is multi-language; OCR language models other than English are not configured by default.
- **Product-name inference** only works on images tagged **Front**.
- **Food-article date exemption** (proviso to Rule 6(1)(d)) and the **pan masala / medical device** carve-outs are not wired to rules.
- **Placement analysis** is an edge-touch heuristic, not full layout analysis.
- **E-commerce:** screenshots use the same OCR pipeline; there is no URL scraping.
- **No offline mode** for field use yet.
- **Docker files** are not build-tested.

---

## 20. Roadmap

- Real-OCR evaluation set and accuracy tuning; EasyOCR option
- Tiered font-size thresholds from the Rules, optional automatic scale detection
- Full layout analysis (principal display panel, grouping, obscured text)
- Proper multi-language OCR models and reviewed Hindi/Punjabi/regional vocabularies
- Manufacturer-level violation history and risk-based inspection prioritisation
- Offline capture and sync for field officers; mobile-friendly capture flow
- Category-specific exemptions (food, pan masala, medical devices)
- Production hardening: object storage, monitoring, rate limiting

---

## 21. Team and license

**Team:** _Kamran Akbar, Bhavya, Prashansa Kumari, Ayush Rai, Aditya Raj, Tanvi Singh_

**License:** _Not an open-source project_

Built for Smart India Hackathon 2026.