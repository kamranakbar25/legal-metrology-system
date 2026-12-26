"""
rules/quantity_rules.py
--------------------------
Net quantity presence + basic sanity checks (Section 9). Deliberately
does NOT attempt to validate a quantity against a category-specific
minimum/standard pack size table — that requires a maintained reference
dataset outside this MVP's scope, so we stick to presence + parseable
format.
"""
from rules.base import BaseRule, RuleResult
from compliance.models import DeclarationField

_VALID_UNITS = {"g", "kg", "ml", "l", "mg", "pcs"}


class NetQuantityPresenceRule(BaseRule):
    rule_id = "LM-QTY-001"

    def validate(self, product, declarations):
        rows = declarations.get(DeclarationField.NET_QUANTITY, [])
        decl = self.best_declaration(rows)

        if decl is None:
            return RuleResult(
                status="NON_COMPLIANT",
                severity="HIGH",
                confidence="MEDIUM",
                field=DeclarationField.NET_QUANTITY,
                message="Net quantity declaration not detected.",
                recommended_action="Verify a clear image of the net quantity declaration was captured.",
            )

        band = self.confidence_band(decl.confidence)
        evidence = [e for e in [self.evidence_from_declaration(decl)] if e]

        if not decl.normalized_json or "unit" not in decl.normalized_json:
            return RuleResult(
                status="REVIEW_REQUIRED",
                severity="REVIEW_REQUIRED",
                confidence="LOW",
                field=DeclarationField.NET_QUANTITY,
                message=f"Net quantity text detected ('{decl.value_raw}') but value/unit could not be parsed reliably.",
                evidence=evidence,
            )

        unit = decl.normalized_json.get("unit", "").lower()
        if unit not in _VALID_UNITS:
            return RuleResult(
                status="REVIEW_REQUIRED",
                severity="LOW",
                confidence="MEDIUM",
                field=DeclarationField.NET_QUANTITY,
                message=f"Net quantity unit '{unit}' is not a recognized standard unit; verify manually.",
                evidence=evidence,
            )

        if band == "LOW":
            return RuleResult(
                status="REVIEW_REQUIRED",
                severity="REVIEW_REQUIRED",
                confidence="LOW",
                field=DeclarationField.NET_QUANTITY,
                message="Net quantity parsed but OCR confidence is low; verify manually.",
                evidence=evidence,
            )

        return RuleResult(
            status="COMPLIANT",
            confidence=band,
            field=DeclarationField.NET_QUANTITY,
            message=f"Net quantity detected: {decl.value_normalized}.",
            evidence=evidence,
        )
