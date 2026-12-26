"""
rules/declaration_rules.py
----------------------------
General mandatory-declaration presence checks (Section 9 of the master
spec). Presence-only checks by design for the MVP — deeper validation
(address completeness, entity-type correctness) is flagged as
REVIEW_REQUIRED rather than guessed at, since that needs human judgment
an OCR+regex pipeline shouldn't fake confidence about.
"""
from rules.base import BaseRule, RuleResult
from compliance.models import DeclarationField


class ProductNamePresenceRule(BaseRule):
    rule_id = "LM-DECL-001"

    def validate(self, product, declarations):
        rows = declarations.get(DeclarationField.PRODUCT_NAME, [])
        decl = self.best_declaration(rows)
        if decl is None:
            return RuleResult(
                status="NON_COMPLIANT",
                severity="HIGH",
                confidence="MEDIUM",
                field=DeclarationField.PRODUCT_NAME,
                message="Product/generic name not detected on any submitted image.",
                recommended_action="Verify a clear image of the product name/generic name was captured.",
            )
        band = self.confidence_band(decl.confidence)
        if band == "LOW":
            return RuleResult(
                status="REVIEW_REQUIRED",
                severity="REVIEW_REQUIRED",
                confidence="LOW",
                field=DeclarationField.PRODUCT_NAME,
                message="Product name detected but OCR confidence is low; verify manually.",
                evidence=[e for e in [self.evidence_from_declaration(decl)] if e],
            )
        return RuleResult(
            status="COMPLIANT",
            confidence=band,
            field=DeclarationField.PRODUCT_NAME,
            message="Product/generic name detected.",
            evidence=[e for e in [self.evidence_from_declaration(decl)] if e],
        )


class ManufacturerPackerImporterPresenceRule(BaseRule):
    """
    LMPC Rules require the name/address of at least one of
    manufacturer/packer/importer. This rule checks presence of *any* of
    the three roles rather than requiring all three — matching the
    "relevant entity type" nuance flagged in Section 9. Verify the exact
    current wording of the governing rule before relying on this in a
    real enforcement context.
    """
    rule_id = "LM-MFR-001"

    _ROLE_FIELDS = [
        DeclarationField.MANUFACTURER_NAME,
        DeclarationField.PACKER_NAME,
        DeclarationField.IMPORTER_NAME,
    ]

    def validate(self, product, declarations):
        found = []
        for field_name in self._ROLE_FIELDS:
            decl = self.best_declaration(declarations.get(field_name, []))
            if decl is not None:
                found.append(decl)

        if not found:
            return RuleResult(
                status="NON_COMPLIANT",
                severity="CRITICAL",
                confidence="MEDIUM",
                field="manufacturer_packer_importer",
                message="No manufacturer, packer, or importer name/address detected.",
                recommended_action="Verify a clear image of the manufacturer/packer/importer block was captured.",
            )

        best = max(found, key=lambda d: d.confidence)
        band = self.confidence_band(best.confidence)
        evidence = [e for e in (self.evidence_from_declaration(d) for d in found) if e]

        if band == "LOW":
            return RuleResult(
                status="REVIEW_REQUIRED",
                severity="REVIEW_REQUIRED",
                confidence="LOW",
                field="manufacturer_packer_importer",
                message="Manufacturer/packer/importer detected but OCR confidence is low; verify address completeness manually.",
                evidence=evidence,
            )

        return RuleResult(
            status="COMPLIANT",
            confidence=band,
            field="manufacturer_packer_importer",
            message=f"{best.get_field_name_display()} detected.",
            evidence=evidence,
        )


class ConsumerCarePresenceRule(BaseRule):
    rule_id = "LM-CC-001"

    def validate(self, product, declarations):
        rows = declarations.get(DeclarationField.CONSUMER_CARE, [])
        decl = self.best_declaration(rows)
        if decl is None:
            return RuleResult(
                status="NON_COMPLIANT",
                severity="HIGH",
                confidence="MEDIUM",
                field=DeclarationField.CONSUMER_CARE,
                message="No consumer-care phone number or email detected.",
                recommended_action="Manual verification required — confirm no consumer care details exist on any panel.",
            )
        band = self.confidence_band(decl.confidence)
        return RuleResult(
            status="COMPLIANT" if band != "LOW" else "REVIEW_REQUIRED",
            severity="REVIEW_REQUIRED" if band == "LOW" else "LOW",
            confidence=band,
            field=DeclarationField.CONSUMER_CARE,
            message="Consumer care details detected." if band != "LOW" else "Consumer care details detected with low confidence; verify manually.",
            evidence=[e for e in [self.evidence_from_declaration(decl)] if e],
        )
