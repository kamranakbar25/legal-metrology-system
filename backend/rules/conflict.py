"""
rules/conflict.py
--------------------
Multi-image consistency checking (Section 12 of the master spec). Not a
BaseRule subclass — it doesn't check one product against one legal
requirement, it cross-checks a product's own declarations against each
other. Still produces the same ComplianceCheck/Violation shape so it
flows through the same persistence path as ordinary rules (see engine.py).

Comparison is source-image-aware: only declarations whose source OCR
result came from *different* ProductImage rows are compared, since two
overlapping OCR lines on the same image are the same statement, not a
conflict.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from compliance.models import DeclarationField, ExtractedDeclaration
from rules.base import RuleResult, EvidenceRef

# Fields worth cross-checking for conflicts (Section 12's explicit list)
_CONFLICT_FIELDS = [
    DeclarationField.MRP,
    DeclarationField.NET_QUANTITY,
    DeclarationField.PRODUCT_NAME,
    DeclarationField.MANUFACTURER_NAME,
    DeclarationField.MANUFACTURING_DATE,
    DeclarationField.BATCH_NUMBER,
    DeclarationField.COUNTRY_OF_ORIGIN,
]

# Numeric tolerance so trivial formatting differences (₹45.00 vs ₹45.0)
# don't get flagged as conflicts.
_NUMERIC_TOLERANCE = {
    DeclarationField.MRP: 0.01,
    DeclarationField.NET_QUANTITY: 0.01,
}


@dataclass
class ConflictFinding:
    field: str
    values: List[str]              # the distinct conflicting values, human-readable
    declarations: List[ExtractedDeclaration]


class ConflictDetector:
    def detect(self, declarations: Dict[str, List[ExtractedDeclaration]]) -> List[ConflictFinding]:
        findings: List[ConflictFinding] = []
        for field_name in _CONFLICT_FIELDS:
            rows = declarations.get(field_name, [])
            # only compare rows sourced from genuinely different images
            by_image = {}
            for row in rows:
                if not row.source_ocr_result:
                    continue
                image_id = row.source_ocr_result.product_image_id
                # keep the highest-confidence declaration per image
                existing = by_image.get(image_id)
                if existing is None or row.confidence > existing.confidence:
                    by_image[image_id] = row

            if len(by_image) < 2:
                continue  # need at least 2 different images to have a "conflict"

            finding = self._compare(field_name, list(by_image.values()))
            if finding:
                findings.append(finding)
        return findings

    def _compare(self, field_name: str, rows: List[ExtractedDeclaration]) -> ConflictFinding | None:
        if field_name in _NUMERIC_TOLERANCE:
            key = "amount" if field_name == DeclarationField.MRP else "value"
            numeric_values = []
            for row in rows:
                if row.normalized_json and key in row.normalized_json:
                    numeric_values.append((row, float(row.normalized_json[key])))
            if len(numeric_values) < 2:
                return None
            tol = _NUMERIC_TOLERANCE[field_name]
            base = numeric_values[0][1]
            if all(abs(v - base) <= tol for _, v in numeric_values):
                return None
            return ConflictFinding(
                field=field_name,
                values=[row.value_normalized or row.value_raw for row, _ in numeric_values],
                declarations=[row for row, _ in numeric_values],
            )

        # non-numeric fields: compare normalized string values (case/whitespace-insensitive)
        normalized_values = {
            (row.value_normalized or row.value_raw).strip().lower(): row for row in rows
        }
        if len(normalized_values) < 2:
            return None
        return ConflictFinding(
            field=field_name,
            values=[row.value_normalized or row.value_raw for row in normalized_values.values()],
            declarations=list(normalized_values.values()),
        )

    @staticmethod
    def to_rule_result(finding: ConflictFinding) -> RuleResult:
        evidence = []
        for decl in finding.declarations:
            source = decl.source_ocr_result
            if source:
                evidence.append(
                    EvidenceRef(
                        product_image_id=source.product_image_id,
                        bbox=source.bbox,
                        ocr_text=source.text,
                        confidence=source.confidence,
                    )
                )
        values_str = " vs ".join(finding.values)
        return RuleResult(
            status="REVIEW_REQUIRED",
            severity="HIGH",
            confidence="MEDIUM",
            field=f"conflict:{finding.field}",
            message=f"Conflicting values detected for {finding.field} across images: {values_str}.",
            recommended_action="Manual review required to determine the correct declared value.",
            evidence=evidence,
        )
