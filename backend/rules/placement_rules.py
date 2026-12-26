"""
rules/placement_rules.py
----------------------------
Placement/visibility analysis (Section 11 of the master spec): flags
mandatory declarations whose OCR bounding box touches the edge of the
image, since that's a strong, cheap signal the text is cut off or
partially outside the frame — a real placement/visibility concern
distinct from OCR confidence (which is about legibility, not framing).

Deliberately conservative: this only flags an edge-touching bbox as
REVIEW_REQUIRED ("possibly cut off, re-verify"), never as a hard
NON_COMPLIANT — a bbox touching the image edge could just as easily
mean the photo was framed slightly too tight, not that the physical
label itself is cut off. That distinction needs a human eye.
"""
from __future__ import annotations

from typing import List

from rules.base import BaseRule, RuleResult, EvidenceRef
from compliance.models import DeclarationField, ExtractedDeclaration

DEFAULT_TARGET_FIELDS = [
    DeclarationField.MRP,
    DeclarationField.NET_QUANTITY,
    DeclarationField.MANUFACTURER_NAME,
    DeclarationField.CONSUMER_CARE,
]

EDGE_MARGIN_PX = 3  # bbox within this many pixels of the image edge counts as "touching"


def _touches_edge(bbox: List[int], width: int, height: int) -> bool:
    if not bbox or len(bbox) != 4 or not width or not height:
        return False
    x_min, y_min, x_max, y_max = bbox
    return (
        x_min <= EDGE_MARGIN_PX or y_min <= EDGE_MARGIN_PX
        or x_max >= width - EDGE_MARGIN_PX or y_max >= height - EDGE_MARGIN_PX
    )


class PlacementVisibilityRule(BaseRule):
    rule_id = "LM-PLACE-001"

    def validate(self, product, declarations):
        spec = (self.legal_rule.condition_spec if self.legal_rule else {}) or {}
        target_fields = spec.get("target_fields", DEFAULT_TARGET_FIELDS)

        flagged: List[str] = []
        evidence: List[EvidenceRef] = []
        checked_any = False

        for field_name in target_fields:
            rows: List[ExtractedDeclaration] = declarations.get(field_name, [])
            decl = self.best_declaration(rows)
            if decl is None or decl.source_ocr_result is None:
                continue

            checked_any = True
            source = decl.source_ocr_result
            image = source.product_image
            width, height = image.width_px, image.height_px
            if not width or not height:
                continue  # dimensions weren't recorded (e.g. preprocessing didn't run) — skip rather than guess

            if _touches_edge(source.bbox, width, height):
                flagged.append(field_name)
                ev = self.evidence_from_declaration(decl)
                if ev:
                    evidence.append(ev)

        if not checked_any:
            return RuleResult(
                status="NOT_APPLICABLE",
                confidence="HIGH",
                field="placement_visibility",
                message="No target fields with recorded image dimensions available to assess placement.",
            )

        if flagged:
            return RuleResult(
                status="REVIEW_REQUIRED",
                severity="REVIEW_REQUIRED",
                confidence="MEDIUM",
                field="placement_visibility",
                message=f"Declaration(s) possibly cut off or partially outside the image frame: {', '.join(flagged)}.",
                recommended_action="Re-capture the image ensuring the full declaration panel is within frame, or verify manually.",
                evidence=evidence,
            )

        return RuleResult(
            status="COMPLIANT",
            confidence="MEDIUM",
            field="placement_visibility",
            message="Checked declarations are fully within the image frame.",
        )
