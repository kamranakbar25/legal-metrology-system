"""
reports/services.py
-----------------------
Builds the report context (Section 18) and renders it to PDF (xhtml2pdf —
pure Python, no native library dependency, unlike WeasyPrint which needs
Pango/Cairo/GDK-Pixbuf that are often missing on Windows) and/or DOCX
(python-docx, for the editable export requirement).
"""
from __future__ import annotations

import io
from typing import List

from django.template.loader import render_to_string
from django.utils import timezone

from evidence.models import Violation


def build_report_context(inspection) -> dict:
    products_ctx = []
    for product in inspection.products.prefetch_related(
        "compliance_checks__rule", "declarations"
    ).all():
        checks = list(product.compliance_checks.select_related("rule").order_by("rule__rule_id"))
        violations = list(
            Violation.objects.filter(compliance_check__product=product)
            .select_related("compliance_check__rule")
        )
        declarations = list(product.declarations.all())

        from rules.scoring import compute_compliance_score
        score = compute_compliance_score(violations)

        products_ctx.append({
            "product": product,
            "checks": checks,
            "violations": violations,
            "declarations": declarations,
            "score": score,
        })

    return {
        "inspection": inspection,
        "products": products_ctx,
        "generated_at": timezone.now(),
    }


def render_pdf(inspection, generated_by) -> bytes:
    from xhtml2pdf import pisa

    context = build_report_context(inspection)
    context["generated_by"] = generated_by.get_full_name() or generated_by.username
    html_string = render_to_string("report.html", context)

    buffer = io.BytesIO()
    result = pisa.CreatePDF(html_string, dest=buffer)
    if result.err:
        raise RuntimeError(f"PDF generation failed (xhtml2pdf error code {result.err}).")
    return buffer.getvalue()


def render_docx(inspection, generated_by) -> bytes:
    from docx import Document
    from docx.shared import Pt, RGBColor

    context = build_report_context(inspection)
    doc = Document()

    title = doc.add_heading("Legal Metrology Compliance Inspection Report", level=1)
    doc.add_paragraph("AI-assisted Legal Metrology Compliance Inspection System")

    meta = doc.add_table(rows=0, cols=2)
    for label, value in [
        ("Inspection ID", f"#{inspection.id}"),
        ("Date", inspection.date_time.strftime("%d %b %Y, %H:%M")),
        ("Inspector", inspection.inspector.get_full_name() or inspection.inspector.username),
        ("Location", inspection.location),
        ("Market/Store", inspection.market_name or "—"),
        ("Seller", inspection.seller_name or "—"),
    ]:
        row = meta.add_row().cells
        row[0].text, row[1].text = label, value

    for p_ctx in context["products"]:
        product = p_ctx["product"]
        doc.add_heading(f"Product: {product.name or 'Unnamed product'} ({product.brand or '—'})", level=2)
        score = p_ctx["score"]
        score_para = doc.add_paragraph()
        run = score_para.add_run(f"Compliance Score: {score.score}/100  —  Status: {score.status}")
        run.bold = True
        run.font.size = Pt(13)
        if score.status == "NON_COMPLIANT":
            run.font.color.rgb = RGBColor(0xA1, 0x1D, 0x1D)
        elif score.status == "REVIEW_REQUIRED":
            run.font.color.rgb = RGBColor(0x93, 0x70, 0x1A)
        else:
            run.font.color.rgb = RGBColor(0x1A, 0x7A, 0x3C)

        doc.add_heading("Compliance Checks", level=3)
        table = doc.add_table(rows=1, cols=4)
        table.style = "Light Grid Accent 1"
        hdr = table.rows[0].cells
        hdr[0].text, hdr[1].text, hdr[2].text, hdr[3].text = "Rule", "Status", "Confidence", "Notes"
        for check in p_ctx["checks"]:
            row = table.add_row().cells
            row[0].text = f"{check.rule.rule_id} — {check.rule.title}"
            row[1].text = check.status
            row[2].text = check.confidence
            row[3].text = check.message

        if p_ctx["violations"]:
            doc.add_heading("Violations", level=3)
            vtable = doc.add_table(rows=1, cols=3)
            vtable.style = "Light Grid Accent 1"
            hdr = vtable.rows[0].cells
            hdr[0].text, hdr[1].text, hdr[2].text = "Field", "Severity", "Description"
            for v in p_ctx["violations"]:
                row = vtable.add_row().cells
                row[0].text, row[1].text, row[2].text = v.field, v.severity, v.description

    doc.add_heading("Inspector Remarks", level=2)
    doc.add_paragraph(inspection.notes or "None recorded.")

    doc.add_paragraph()
    disclaimer = doc.add_paragraph()
    disclaimer_run = disclaimer.add_run(
        "Disclaimer: System-generated results are intended to assist inspection and preliminary "
        "compliance assessment. Final legal determination remains with the competent authority."
    )
    disclaimer_run.italic = True
    disclaimer_run.font.size = Pt(9)

    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()