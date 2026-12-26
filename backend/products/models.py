"""
products app
------------
Product = one physical item logged under an Inspection.
ProductImage = one photo of that item (front/back/side/MRP/etc.), storing
BOTH the original (untouched, for evidentiary integrity) and the
processed version produced by the OpenCV preprocessing step.

Kept deliberately free of OCR/compliance fields — those live in the
`ocr` and `compliance` apps and reference back via FK, so this table
never becomes the "one huge Product table" the spec explicitly warns
against.
"""
import os
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from inspections.models import Inspection


def product_image_upload_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"products/{instance.product_id}/originals/{uuid.uuid4().hex}{ext}"


def product_image_processed_upload_path(instance, filename):
    ext = os.path.splitext(filename)[1].lower()
    return f"products/{instance.product_id}/processed/{uuid.uuid4().hex}{ext}"


def validate_image_file(file):
    max_bytes = settings.MAX_IMAGE_UPLOAD_SIZE_MB * 1024 * 1024
    if file.size > max_bytes:
        raise ValidationError(f"Image exceeds max size of {settings.MAX_IMAGE_UPLOAD_SIZE_MB} MB.")
    content_type = getattr(file, "content_type", None)
    if content_type and content_type not in settings.ALLOWED_IMAGE_CONTENT_TYPES:
        raise ValidationError(f"Unsupported image type: {content_type}")


class ProductCategory(models.TextChoices):
    """
    Drives rule applicability (Section 8/26(a)/medical-device provisos in
    the rule engine) — kept as a controlled choice list rather than free
    text so `LegalRule.condition_spec` can reliably match on it.
    """
    GENERAL = "GENERAL", "General packaged commodity"
    FOOD = "FOOD", "Food / FMCG"
    COSMETIC = "COSMETIC", "Cosmetic"
    PAN_MASALA = "PAN_MASALA", "Pan masala"
    MEDICAL_DEVICE = "MEDICAL_DEVICE", "Medical device"
    HOUSEHOLD = "HOUSEHOLD", "Household commodity"
    OTHER = "OTHER", "Other"


class Product(models.Model):
    inspection = models.ForeignKey(Inspection, on_delete=models.CASCADE, related_name="products")
    name = models.CharField(max_length=255, blank=True, help_text="As declared/observed; may be refined after OCR")
    brand = models.CharField(max_length=255, blank=True)
    category = models.CharField(max_length=30, choices=ProductCategory.choices, default=ProductCategory.GENERAL)
    batch_number = models.CharField(max_length=100, blank=True)
    source = models.CharField(
        max_length=20,
        choices=[("PHYSICAL", "Physical inspection"), ("ECOMMERCE", "E-commerce listing")],
        default="PHYSICAL",
    )
    is_imported = models.BooleanField(default=False, help_text="Feeds importer-specific rule conditions")

    # E-commerce-listing-specific input (Section 13 / Rule 6(10A) check).
    # Null = unknown/not applicable, so the rule engine can distinguish
    # "not checked yet" from an actual True/False finding.
    ecommerce_has_country_filter = models.BooleanField(
        null=True, blank=True,
        help_text="For source=ECOMMERCE imported listings: does the listing provide a "
        "searchable/sortable country-of-origin filter? (Rule 6(10A))",
    )

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["brand", "name"]),
            models.Index(fields=["category"]),
        ]

    def __str__(self):
        return f"{self.name or 'Unnamed product'} ({self.brand})".strip()


class ProductImage(models.Model):
    class ImageType(models.TextChoices):
        FRONT = "FRONT", "Front"
        BACK = "BACK", "Back"
        SIDE = "SIDE", "Side"
        TOP_BOTTOM = "TOP_BOTTOM", "Top / Bottom"
        MRP = "MRP", "MRP sticker/label"
        OTHER = "OTHER", "Other"

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="images")
    image_type = models.CharField(max_length=20, choices=ImageType.choices, default=ImageType.OTHER)

    original_file = models.ImageField(upload_to=product_image_upload_path, validators=[validate_image_file])
    processed_file = models.ImageField(upload_to=product_image_processed_upload_path, null=True, blank=True)

    width_px = models.PositiveIntegerField(null=True, blank=True)
    height_px = models.PositiveIntegerField(null=True, blank=True)

    # Optional calibration inputs for font-size/readability analysis (Section 10)
    reference_object_width_mm = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    reference_object_width_px = models.PositiveIntegerField(null=True, blank=True)

    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["uploaded_at"]
        indexes = [models.Index(fields=["product", "image_type"])]

    def __str__(self):
        return f"{self.get_image_type_display()} image for product #{self.product_id}"
