"""
compliance app
---------------
Sits between raw OCR and the legal rule engine:

  OCRResult (raw text+bbox)
      → ExtractedDeclaration (normalized field: MRP, net_quantity, ...)
          → ComplianceCheck (result of running one LegalRule against a Product)

Keeping ExtractedDeclaration on Product (not per-image) is what makes
multi-image conflict detection (Section 12) a simple query: group this
table by product+field_name and compare `value_normalized` across rows
that came from different source images.
"""
from django.db import models

from products.models import Product
from ocr.models import OCRResult


class DeclarationField(models.TextChoices):
    PRODUCT_NAME = "product_name", "Product name"
    GENERIC_NAME = "generic_name", "Generic name"
    MANUFACTURER_NAME = "manufacturer_name", "Manufacturer name"
    MANUFACTURER_ADDRESS = "manufacturer_address", "Manufacturer address"
    PACKER_NAME = "packer_name", "Packer name"
    PACKER_ADDRESS = "packer_address", "Packer address"
    IMPORTER_NAME = "importer_name", "Importer name"
    IMPORTER_ADDRESS = "importer_address", "Importer address"
    NET_QUANTITY = "net_quantity", "Net quantity"
    MRP = "mrp", "MRP"
    MANUFACTURING_DATE = "manufacturing_date", "Manufacturing date"
    PACKING_DATE = "packing_date", "Packing date"
    IMPORT_DATE = "import_date", "Import date"
    CONSUMER_CARE = "consumer_care", "Consumer care details"
    COUNTRY_OF_ORIGIN = "country_of_origin", "Country of origin"
    BATCH_NUMBER = "batch_number", "Batch number"


class ExtractedDeclaration(models.Model):
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="declarations")
    field_name = models.CharField(max_length=40, choices=DeclarationField.choices)

    value_raw = models.CharField(max_length=500, help_text="As read from OCR, unmodified")
    value_normalized = models.CharField(
        max_length=500, blank=True, help_text="Parsed/normalized form, e.g. {'value':200,'unit':'g'} as text"
    )
    normalized_json = models.JSONField(
        null=True, blank=True, help_text="Structured normalized value where applicable (dates, quantities, MRP)"
    )

    source_ocr_result = models.ForeignKey(
        OCRResult, on_delete=models.SET_NULL, null=True, blank=True, related_name="declarations"
    )
    confidence = models.FloatField(help_text="Inherited/derived from source OCR confidence")
    extraction_method = models.CharField(
        max_length=30,
        choices=[("REGEX", "Regex"), ("FUZZY", "Fuzzy match"), ("MANUAL", "Manually entered/corrected")],
        default="REGEX",
    )

    is_manually_edited = models.BooleanField(default=False, help_text="True once an officer overrides the AI value")
    edited_by = models.ForeignKey(
        "accounts.User", on_delete=models.SET_NULL, null=True, blank=True, related_name="edited_declarations"
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["product", "field_name"]
        indexes = [models.Index(fields=["product", "field_name"])]

    def __str__(self):
        return f"{self.get_field_name_display()} = {self.value_raw!r} (product #{self.product_id})"


class ComplianceCheck(models.Model):
    class Status(models.TextChoices):
        COMPLIANT = "COMPLIANT", "Compliant"
        NON_COMPLIANT = "NON_COMPLIANT", "Non-compliant"
        REVIEW_REQUIRED = "REVIEW_REQUIRED", "Review required"
        NOT_APPLICABLE = "NOT_APPLICABLE", "Not applicable"

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="compliance_checks")
    rule = models.ForeignKey("rules.LegalRule", on_delete=models.PROTECT, related_name="compliance_checks")

    status = models.CharField(max_length=20, choices=Status.choices)
    confidence = models.CharField(
        max_length=10, choices=[("HIGH", "High"), ("MEDIUM", "Medium"), ("LOW", "Low")], default="MEDIUM"
    )
    message = models.TextField(blank=True)

    checked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-checked_at"]
        indexes = [models.Index(fields=["product", "status"])]
        # A product should only have one active check per rule per scan run;
        # re-scans create new rows rather than overwrite, preserving history.
        constraints = []

    def __str__(self):
        return f"{self.rule.rule_id} → {self.status} (product #{self.product_id})"
