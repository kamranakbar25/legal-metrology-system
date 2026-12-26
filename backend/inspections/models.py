"""
inspections app
----------------
An Inspection is the top-level case record an officer opens in the field
("I visited this market/store on this date"). One Inspection can contain
multiple Products (Section 2 of the master spec: "Allow multiple images
for one product" — and implicitly, multiple products per visit).
"""
from django.conf import settings
from django.db import models


class Inspection(models.Model):
    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        IN_PROGRESS = "IN_PROGRESS", "In progress"
        COMPLETED = "COMPLETED", "Completed"
        CLOSED = "CLOSED", "Closed"

    inspector = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="inspections"
    )
    date_time = models.DateTimeField()
    location = models.CharField(max_length=255, help_text="Free-text location / address")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    market_name = models.CharField(max_length=255, blank=True)
    seller_name = models.CharField(max_length=255, blank=True)
    distributor_name = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-date_time"]
        indexes = [
            models.Index(fields=["inspector", "date_time"]),
            models.Index(fields=["status"]),
        ]

    def __str__(self):
        return f"Inspection #{self.pk} — {self.market_name or self.location} ({self.date_time:%Y-%m-%d})"

    def mark_in_progress(self):
        """Auto-transition DRAFT -> IN_PROGRESS the moment real work starts
        (first product logged / first scan triggered). Never overrides a
        status an officer has moved further along (COMPLETED/CLOSED)."""
        if self.status == self.Status.DRAFT:
            self.status = self.Status.IN_PROGRESS
            self.save(update_fields=["status", "updated_at"])

    def refresh_completion_status(self):
        """Auto-transition -> COMPLETED once scanning has actually run for
        this inspection AND every violation it raised (if any) has been
        reviewed by a human. Local import avoids a circular import
        (evidence -> compliance -> products -> inspections).

        NOTE: a clean scan (rules ran but raised zero violations) must
        still be able to complete the inspection — it should not stay
        stuck on IN_PROGRESS forever just because there was nothing to
        review. Only an inspection that hasn't been scanned at all yet
        (no ComplianceCheck rows) is left alone.
        """
        from compliance.models import ComplianceCheck
        from evidence.models import Violation

        checks = ComplianceCheck.objects.filter(product__inspection=self)
        if not checks.exists():
            return

        still_pending = Violation.objects.filter(
            compliance_check__product__inspection=self,
            human_review_status=Violation.ReviewStatus.PENDING,
        ).exists()

        if not still_pending and self.status in (self.Status.DRAFT, self.Status.IN_PROGRESS):
            self.status = self.Status.COMPLETED
            self.save(update_fields=["status", "updated_at"])