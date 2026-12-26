"""
evidence app
------------
Violation = a human-facing finding raised from a ComplianceCheck.
Evidence = the visual/textual proof backing a Violation (crop, bbox,
OCR snapshot, rule text) — Section 16 of the spec, click-a-violation-
to-see-the-highlighted-region.
Review = the human-in-the-loop decision on a Violation (Section 17).

Review is here (not in accounts) because it's conceptually "one more
piece of evidence/state" attached to a Violation, and keeping it next
to Violation keeps that whole read path (violation + evidence + review)
in one app.
"""
import os
import uuid

from django.conf import settings
from django.db import models

from compliance.models import ComplianceCheck
from products.models import ProductImage


def evidence_crop_upload_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"evidence/{instance.violation_id}/{uuid.uuid4().hex}{ext}"


class Violation(models.Model):
    class Severity(models.TextChoices):
        CRITICAL = "CRITICAL", "Critical"
        HIGH = "HIGH", "High"
        MEDIUM = "MEDIUM", "Medium"
        LOW = "LOW", "Low"
        REVIEW_REQUIRED = "REVIEW_REQUIRED", "Review required"

    class ReviewStatus(models.TextChoices):
        PENDING = "PENDING", "Pending review"
        ACCEPTED = "ACCEPTED", "Accepted"
        REJECTED = "REJECTED", "Rejected"
        MODIFIED = "MODIFIED", "Modified"
        FALSE_POSITIVE = "FALSE_POSITIVE", "Marked false positive"

    compliance_check = models.ForeignKey(ComplianceCheck, on_delete=models.CASCADE, related_name="violations")
    field = models.CharField(max_length=40, help_text="Declaration field this violation concerns, e.g. 'mrp'")
    description = models.TextField()
    severity = models.CharField(max_length=20, choices=Severity.choices)
    confidence = models.CharField(
        max_length=10, choices=[("HIGH", "High"), ("MEDIUM", "Medium"), ("LOW", "Low")], default="MEDIUM"
    )
    recommended_action = models.TextField(blank=True)
    human_review_status = models.CharField(max_length=20, choices=ReviewStatus.choices, default=ReviewStatus.PENDING)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-severity", "-created_at"]
        indexes = [
            models.Index(fields=["severity", "human_review_status"]),
        ]

    def __str__(self):
        return f"Violation #{self.pk} [{self.severity}] {self.field} — {self.compliance_check.rule.rule_id}"


class Evidence(models.Model):
    violation = models.ForeignKey(Violation, on_delete=models.CASCADE, related_name="evidence_items")
    product_image = models.ForeignKey(ProductImage, on_delete=models.CASCADE, related_name="evidence_items")

    cropped_image = models.ImageField(upload_to=evidence_crop_upload_path, null=True, blank=True)
    bbox = models.JSONField(help_text="[x_min, y_min, x_max, y_max] on the source image")
    ocr_text_snapshot = models.TextField(blank=True, help_text="OCR text at time of violation, frozen for audit")
    confidence = models.FloatField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = "Evidence"
        ordering = ["created_at"]

    def __str__(self):
        return f"Evidence for violation #{self.violation_id} (image #{self.product_image_id})"


class Review(models.Model):
    violation = models.OneToOneField(Violation, on_delete=models.CASCADE, related_name="review")
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="reviews")
    decision = models.CharField(max_length=20, choices=Violation.ReviewStatus.choices)
    remarks = models.TextField(blank=True)
    timestamp = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Review of violation #{self.violation_id} by {self.reviewer} — {self.decision}"
