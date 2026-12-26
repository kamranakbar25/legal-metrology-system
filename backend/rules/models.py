"""
rules app
---------
Metadata store for legal rules. This is deliberately NOT where the
validation logic lives — that's Python code in the `rules/` engine
package (added in the rule-engine build step: base.py, mrp_rules.py,
engine.py, etc.), registered against a `code_ref` here.

Splitting it this way means:
  - Admins can adjust severity, applicability conditions, and legal text
    without a code change or redeploy.
  - The actual COMPLIANT/NON_COMPLIANT decision logic stays in reviewed,
    testable Python, not in an editable DB field (never let an admin
    field directly control PASS/FAIL logic for a legal outcome).

`condition_spec` is a small JSON DSL the engine's applies_to() reads,
e.g. {"category_not_in": ["PAN_MASALA"]} or {"category_in": ["MEDICAL_DEVICE"]}.
"""
from django.db import models


class LegalRule(models.Model):
    class Category(models.TextChoices):
        DECLARATION = "DECLARATION", "General declaration"
        MRP = "MRP", "MRP"
        NET_QUANTITY = "NET_QUANTITY", "Net quantity"
        FONT_READABILITY = "FONT_READABILITY", "Font size / readability"
        DATE = "DATE", "Date declarations"
        IMPORTER = "IMPORTER", "Importer-specific"
        COUNTRY_OF_ORIGIN = "COUNTRY_OF_ORIGIN", "Country of origin"
        ECOMMERCE = "ECOMMERCE", "E-commerce listing"
        PLACEMENT = "PLACEMENT", "Placement / visibility"

    class Severity(models.TextChoices):
        CRITICAL = "CRITICAL", "Critical"
        HIGH = "HIGH", "High"
        MEDIUM = "MEDIUM", "Medium"
        LOW = "LOW", "Low"

    rule_id = models.CharField(max_length=30, unique=True, help_text="e.g. LM-MRP-001")
    code_ref = models.CharField(
        max_length=100,
        help_text="Dotted path to the validator class in the rules engine package, "
        "e.g. rules.engine.mrp_rules.MRPPresenceRule",
    )
    title = models.CharField(max_length=255)
    category = models.CharField(max_length=30, choices=Category.choices)
    severity_default = models.CharField(max_length=10, choices=Severity.choices)

    legal_text_summary = models.TextField(
        help_text="Plain-language summary for display — NOT a substitute for the gazette text. "
        "Verify against https://doca.gov.in/lm-ebook/ before publishing."
    )
    legal_reference = models.CharField(max_length=255, help_text="e.g. 'LMPC Rules 2011, Rule 6'")
    notification_number = models.CharField(
        max_length=100, blank=True, help_text="Gazette notification, e.g. G.S.R. 881(E)"
    )
    effective_date = models.DateField(null=True, blank=True)
    superseded_by = models.ForeignKey(
        "self", on_delete=models.SET_NULL, null=True, blank=True, related_name="supersedes"
    )

    condition_spec = models.JSONField(
        default=dict,
        blank=True,
        help_text="Applicability conditions, e.g. {'category_not_in': ['PAN_MASALA']}",
    )

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["rule_id"]
        indexes = [models.Index(fields=["category", "is_active"])]

    def __str__(self):
        return f"{self.rule_id} — {self.title}"
