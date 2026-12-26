"""
reports app
-----------
One generated Report per (inspection, generation event) — kept
re-generatable rather than singleton-per-inspection, since an inspector
might regenerate after new reviews come in and old PDFs should stay
retrievable as historical record.
"""
import os
import uuid

from django.conf import settings
from django.db import models

from inspections.models import Inspection


def report_pdf_upload_path(instance, filename):
    return f"reports/{instance.inspection_id}/{uuid.uuid4().hex}.pdf"


def report_docx_upload_path(instance, filename):
    return f"reports/{instance.inspection_id}/{uuid.uuid4().hex}.docx"


class Report(models.Model):
    inspection = models.ForeignKey(Inspection, on_delete=models.CASCADE, related_name="reports")
    generated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reports")

    pdf_file = models.FileField(upload_to=report_pdf_upload_path, null=True, blank=True)
    docx_file = models.FileField(upload_to=report_docx_upload_path, null=True, blank=True)

    generated_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-generated_at"]

    def __str__(self):
        return f"Report for inspection #{self.inspection_id} generated {self.generated_at:%Y-%m-%d %H:%M}"
