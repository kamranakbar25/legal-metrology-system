"""
ocr app
-------
Stores raw OCR output per image — text + bbox + confidence, never just
raw text (per Section 5 of the spec, bboxes are needed for placement
and font-size analysis, and confidence drives the REVIEW_REQUIRED
downgrade logic in the rule engine).

The actual OCRService/PaddleOCRService/TesseractService/MockOCRService
abstraction is code (services.py), added in the OCR-pipeline build step —
this file only defines what gets persisted.
"""
from django.db import models

from products.models import ProductImage


class OCRResult(models.Model):
    class Engine(models.TextChoices):
        PADDLEOCR = "PADDLEOCR", "PaddleOCR"
        TESSERACT = "TESSERACT", "Tesseract"
        MOCK = "MOCK", "Mock (offline/demo)"

    product_image = models.ForeignKey(ProductImage, on_delete=models.CASCADE, related_name="ocr_results")
    engine = models.CharField(max_length=20, choices=Engine.choices)
    language = models.CharField(max_length=10, default="en", help_text="ISO code, e.g. en, hi, pa")

    text = models.TextField()
    confidence = models.FloatField(help_text="0.0 - 1.0, as reported by the OCR engine")

    # [x_min, y_min, x_max, y_max] in pixel coordinates of the image it was read from
    bbox = models.JSONField()

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["product_image", "-confidence"]
        indexes = [models.Index(fields=["product_image"])]

    def __str__(self):
        preview = (self.text[:40] + "…") if len(self.text) > 40 else self.text
        return f"[{self.engine} {self.confidence:.2f}] {preview}"

    @property
    def confidence_band(self):
        """Used by the extraction layer to decide HIGH/MEDIUM/LOW (Section 30)."""
        if self.confidence >= 0.85:
            return "HIGH"
        if self.confidence >= 0.6:
            return "MEDIUM"
        return "LOW"
