"""
scanning app
------------
Scan = one run of the async pipeline (preprocess → OCR → extract →
rule engine → score) against a Product. Exists as its own model, separate
from Product, so the frontend can poll `GET /api/scan/{id}/` for stage
progress (Section 3 of the spec) without that polling state leaking
into the Product table. The actual Celery task chain (tasks.py) is
added in the OCR-pipeline build step; this model is just the job record
it reports progress into.
"""
from django.conf import settings
from django.db import models

from products.models import Product


class Scan(models.Model):
    class Stage(models.TextChoices):
        QUEUED = "QUEUED", "Queued"
        UPLOADING = "UPLOADING", "Uploading"
        PREPROCESSING = "PREPROCESSING", "Preprocessing"
        DETECTING_TEXT = "DETECTING_TEXT", "Detecting text"
        RUNNING_OCR = "RUNNING_OCR", "Running OCR"
        EXTRACTING_DECLARATIONS = "EXTRACTING_DECLARATIONS", "Extracting declarations"
        APPLYING_RULES = "APPLYING_RULES", "Applying legal rules"
        GENERATING_REPORT = "GENERATING_REPORT", "Generating compliance report"
        DONE = "DONE", "Done"
        FAILED = "FAILED", "Failed"

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="scans")
    triggered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="scans")

    stage = models.CharField(max_length=30, choices=Stage.choices, default=Stage.QUEUED)
    progress_pct = models.PositiveSmallIntegerField(default=0)
    error_message = models.TextField(blank=True)

    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-started_at"]
        indexes = [models.Index(fields=["product", "stage"])]

    def __str__(self):
        return f"Scan #{self.pk} for product #{self.product_id} — {self.stage} ({self.progress_pct}%)"
