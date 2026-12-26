"""
rules/mrp_rules.py
---------------------
MRP presence/format checks (Section 9). Ambiguous or suspicious MRP
values (implausibly low/high, unparseable) are routed to REVIEW_REQUIRED
rather than a hard NON_COMPLIANT — an OCR misread (₹120 vs ₹1200) should
never auto-produce a legal finding, per Section 30's false-positive
handling requirement.
"""
from rules.base import BaseRule, RuleResult
from compliance.models import DeclarationField

# Loose plausibility bounds purely to catch obvious OCR mis-reads
# (e.g. a stray digit dropped/added) — NOT a legal minimum/maximum price rule.
_PLAUSIBLE_MIN_INR = 1.0
_PLAUSIBLE_MAX_INR = 200000.0


class MRPPresenceRule(BaseRule):
    rule_id = "LM-MRP-001"

    def validate(self, product, declarations):
        rows = declarations.get(DeclarationField.MRP, [])
        decl = self.best_declaration(rows)

        if decl is None:
            return RuleResult(
                status="NON_COMPLIANT",
                severity="HIGH",
                confidence="MEDIUM",
                field=DeclarationField.MRP,
                message="MRP declaration not detected on any submitted image.",
                recommended_action="Verify a clear image of the MRP declaration was captured.",
            )

        band = self.confidence_band(decl.confidence)
        evidence = [e for e in [self.evidence_from_declaration(decl)] if e]

        if not decl.normalized_json or "amount" not in decl.normalized_json:
            return RuleResult(
                status="REVIEW_REQUIRED",
                severity="REVIEW_REQUIRED",
                confidence="LOW",
                field=DeclarationField.MRP,
                message=f"MRP text detected ('{decl.value_raw}') but a numeric value could not be parsed reliably.",
                evidence=evidence,
            )

        amount = decl.normalized_json["amount"]
        if not (_PLAUSIBLE_MIN_INR <= amount <= _PLAUSIBLE_MAX_INR):
            return RuleResult(
                status="REVIEW_REQUIRED",
                severity="REVIEW_REQUIRED",
                confidence="LOW",
                field=DeclarationField.MRP,
                message=f"Parsed MRP (₹{amount:,.2f}) is outside a plausible range — likely OCR misread; verify manually.",
                evidence=evidence,
            )

        if band == "LOW":
            return RuleResult(
                status="REVIEW_REQUIRED",
                severity="REVIEW_REQUIRED",
                confidence="LOW",
                field=DeclarationField.MRP,
                message="MRP parsed but OCR confidence is low; verify manually.",
                evidence=evidence,
            )

        return RuleResult(
            status="COMPLIANT",
            confidence=band,
            field=DeclarationField.MRP,
            message=f"MRP detected: {decl.value_normalized}.",
            evidence=evidence,
        )
