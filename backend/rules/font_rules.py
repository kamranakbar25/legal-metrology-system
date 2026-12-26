"""
rules/font_rules.py
-----------------------
Font-size / readability analysis (Section 10 of the master spec).

Pipeline: OCR bbox height (px) → convert to physical mm ONLY if the
inspector supplied a reference scale on the ProductImage
(reference_object_width_px / reference_object_width_mm — e.g. a ruler,
coin, or known package dimension placed in frame) → compare against a
configurable minimum height → PASS/FAIL, mapped onto the standard
ComplianceCheck.Status vocabulary as COMPLIANT/NON_COMPLIANT.

If no reference scale is available, this NEVER fabricates a millimetre
figure from raw pixels — it returns REVIEW_REQUIRED with the exact
"could not reliably determine" message the spec requires, and tells the
inspector how to enable the check (provide a reference scale).

The minimum-height threshold itself is stored on the LegalRule row's
condition_spec (e.g. {"min_height_mm": 1.0, "target_fields": [...]})
rather than hardcoded, since it depends on category/package-size tiers
this MVP hasn't modeled — see the seed_rules.py caveat.
"""
from __future__ import annotations

from typing import List, Optional

from rules.base import BaseRule, RuleResult, EvidenceRef
from compliance.models import ExtractedDeclaration

UNDETERMINED_MESSAGE = (
    "Could not reliably determine physical font size from the provided image. "
    "Provide a reference scale (known package dimension or a reference object "
    "in frame) to enable this check."
)

DEFAULT_TARGET_FIELDS = ["mrp", "net_quantity"]
DEFAULT_MIN_HEIGHT_MM = 1.0  # placeholder threshold — see seed_rules.py caveat


def estimate_char_height_mm(product_image, bbox: List[int]) -> Optional[float]:
    """
    Converts an OCR bbox's pixel height to millimetres using the
    ProductImage's reference scale, if one was supplied. Returns None
    (never a guessed number) when no calibration data exists.
    """
    if not product_image.reference_object_width_px or not product_image.reference_object_width_mm:
        return None
    try:
        px_per_mm = float(product_image.reference_object_width_px) / float(product_image.reference_object_width_mm)
    except (TypeError, ZeroDivisionError):
        return None
    if px_per_mm <= 0 or not bbox or len(bbox) != 4:
        return None
    height_px = bbox[3] - bbox[1]
    if height_px <= 0:
        return None
    return height_px / px_per_mm


class FontSizeReadabilityRule(BaseRule):
    rule_id = "LM-FONT-001"

    def validate(self, product, declarations):
        spec = (self.legal_rule.condition_spec if self.legal_rule else {}) or {}
        target_fields = spec.get("target_fields", DEFAULT_TARGET_FIELDS)
        min_height_mm = spec.get("min_height_mm", DEFAULT_MIN_HEIGHT_MM)

        checked_any = False
        undetermined_any = False
        failing_evidence: List[EvidenceRef] = []
        failing_details = []
        evidence_all: List[EvidenceRef] = []

        for field_name in target_fields:
            rows: List[ExtractedDeclaration] = declarations.get(field_name, [])
            decl = self.best_declaration(rows)
            if decl is None or decl.source_ocr_result is None:
                continue  # presence is checked by other rules; nothing to measure here

            checked_any = True
            source = decl.source_ocr_result
            product_image = source.product_image
            height_mm = estimate_char_height_mm(product_image, source.bbox)
            ev = self.evidence_from_declaration(decl)
            if ev:
                evidence_all.append(ev)

            if height_mm is None:
                undetermined_any = True
                continue

            if height_mm < min_height_mm:
                failing_details.append(f"{field_name} ({height_mm:.2f}mm < required {min_height_mm}mm)")
                if ev:
                    failing_evidence.append(ev)

        if not checked_any:
            return RuleResult(
                status="NOT_APPLICABLE",
                confidence="HIGH",
                field="font_readability",
                message="No target fields with OCR evidence available to assess readability.",
            )

        if failing_details:
            return RuleResult(
                status="NON_COMPLIANT",
                severity="MEDIUM",
                confidence="MEDIUM",
                field="font_readability",
                message="Declared text height below the configured minimum for: " + "; ".join(failing_details),
                recommended_action="Verify letter height with a physical measurement during follow-up inspection.",
                evidence=failing_evidence,
            )

        if undetermined_any:
            return RuleResult(
                status="REVIEW_REQUIRED",
                severity="REVIEW_REQUIRED",
                confidence="LOW",
                field="font_readability",
                message=UNDETERMINED_MESSAGE,
                recommended_action="Re-capture with a reference object (ruler/coin) in frame, or provide known package dimensions.",
                evidence=evidence_all,
            )

        return RuleResult(
            status="COMPLIANT",
            confidence="MEDIUM",
            field="font_readability",
            message="Declared text height meets the configured minimum for all checked fields.",
            evidence=evidence_all,
        )
