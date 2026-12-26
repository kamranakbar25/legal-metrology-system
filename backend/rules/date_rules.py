"""
rules/date_rules.py
-----------------------
Manufacturing/packing/import date presence (Section 9). Only one of
manufacturing-date or packing-date is required to be present for this
MVP check — which one is mandatory can depend on product category and
is left as a condition_spec-driven refinement rather than hardcoded.
"""
from datetime import date, timedelta

from rules.base import BaseRule, RuleResult
from compliance.models import DeclarationField


class ManufacturingOrPackingDatePresenceRule(BaseRule):
    rule_id = "LM-DATE-001"

    def validate(self, product, declarations):
        mfg_rows = declarations.get(DeclarationField.MANUFACTURING_DATE, [])
        pkg_rows = declarations.get(DeclarationField.PACKING_DATE, [])

        mfg_decl = self.best_declaration(mfg_rows)
        pkg_decl = self.best_declaration(pkg_rows)
        decl = mfg_decl or pkg_decl

        if decl is None:
            return RuleResult(
                status="NON_COMPLIANT",
                severity="HIGH",
                confidence="MEDIUM",
                field=DeclarationField.MANUFACTURING_DATE,
                message="Neither manufacturing date nor packing date was detected.",
                recommended_action="Verify a clear image of the date declaration was captured.",
            )

        band = self.confidence_band(decl.confidence)
        evidence = [e for e in [self.evidence_from_declaration(decl)] if e]

        if not decl.normalized_json or "iso_date" not in decl.normalized_json:
            return RuleResult(
                status="REVIEW_REQUIRED",
                severity="REVIEW_REQUIRED",
                confidence="LOW",
                field=decl.field_name,
                message=f"Date text detected ('{decl.value_raw}') but could not be parsed reliably.",
                evidence=evidence,
            )

        parsed = date.fromisoformat(decl.normalized_json["iso_date"])
        today = date.today()
        # Sanity bound: a date more than ~2 years in the future or implausibly
        # old is very likely an OCR misread, not a real declaration — flag
        # for review rather than silently accepting or hard-failing it.
        if parsed > today + timedelta(days=60) or parsed < date(2000, 1, 1):
            return RuleResult(
                status="REVIEW_REQUIRED",
                severity="REVIEW_REQUIRED",
                confidence="LOW",
                field=decl.field_name,
                message=f"Parsed date ({parsed.isoformat()}) looks implausible — likely OCR misread; verify manually.",
                evidence=evidence,
            )

        if band == "LOW":
            return RuleResult(
                status="REVIEW_REQUIRED",
                severity="REVIEW_REQUIRED",
                confidence="LOW",
                field=decl.field_name,
                message="Date parsed but OCR confidence is low; verify manually.",
                evidence=evidence,
            )

        return RuleResult(
            status="COMPLIANT",
            confidence=band,
            field=decl.field_name,
            message=f"{decl.get_field_name_display()} detected: {decl.value_normalized}.",
            evidence=evidence,
        )
