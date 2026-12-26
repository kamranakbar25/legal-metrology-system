"""
rules/base.py
--------------
Every legal rule is a small Python class implementing `validate()`.
`applies_to()` has a generic default driven by `LegalRule.condition_spec`
(so most rules never need to override it — see Section 8/E of the
architecture blueprint: "make the rule conditional instead of applying
a generic rule to every product").

A rule class is looked up at runtime via `LegalRule.code_ref`
(e.g. "rules.mrp_rules.MRPPresenceRule") by the engine — see engine.py.
This means: DB row = legal metadata + applicability config, Python class
= the actual deterministic check. Admins can retire/reconfigure a rule
via the DB without a code change; the pass/fail logic itself always
stays in reviewed code.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field as dataclass_field
from datetime import date
from typing import Dict, List, Optional

from compliance.models import ExtractedDeclaration


@dataclass
class EvidenceRef:
    """Points back to the exact OCR source backing a finding."""
    product_image_id: int
    bbox: List[int]
    ocr_text: str
    confidence: Optional[float] = None


@dataclass
class RuleResult:
    status: str  # ComplianceCheck.Status value
    severity: str = "MEDIUM"  # Violation.Severity value, only meaningful if NON_COMPLIANT/REVIEW_REQUIRED
    confidence: str = "MEDIUM"  # HIGH | MEDIUM | LOW
    message: str = ""
    field: str = ""
    recommended_action: str = ""
    evidence: List[EvidenceRef] = dataclass_field(default_factory=list)


class BaseRule(ABC):
    """Subclasses set `rule_id` to match the corresponding LegalRule.rule_id."""

    rule_id: str = ""
    # Set by RuleEngine before applies_to()/validate() are called, so rules
    # that need config beyond simple applicability (e.g. FontSizeReadabilityRule's
    # min_height_mm, PlacementVisibilityRule's target_fields) can read it
    # from legal_rule.condition_spec without changing every rule's signature.
    legal_rule = None

    def applies_to(self, product, legal_rule) -> bool:
        """
        Generic condition evaluation against `legal_rule.condition_spec`.
        Supported keys (all optional, all must pass — AND semantics):

            category_in:      [str, ...]   product.category must be one of these
            category_not_in:  [str, ...]   product.category must NOT be one of these
            is_imported:      bool         product.is_imported must equal this
            source_in:        [str, ...]   product.source must be one of these
            source_not_in:    [str, ...]   product.source must NOT be one of these
            effective_from:   "YYYY-MM-DD" only apply on/after this date
            effective_until:  "YYYY-MM-DD" only apply strictly before this date
                               (for a rule superseded by a later amendment)

        Subclasses can override this entirely for conditions this DSL
        can't express, but most rules should just rely on condition_spec.
        """
        spec: Dict = legal_rule.condition_spec or {}

        if "category_in" in spec and product.category not in spec["category_in"]:
            return False
        if "category_not_in" in spec and product.category in spec["category_not_in"]:
            return False
        if "is_imported" in spec and product.is_imported != spec["is_imported"]:
            return False
        if "source_in" in spec and product.source not in spec["source_in"]:
            return False
        if "source_not_in" in spec and product.source in spec["source_not_in"]:
            return False
        if "effective_from" in spec:
            cutoff = date.fromisoformat(spec["effective_from"])
            if date.today() < cutoff:
                return False
        if "effective_until" in spec:
            # Exclusive upper bound — used when a rule has been superseded by
            # a later amendment that takes effect on a known future date, so
            # both versions don't fire simultaneously once the new one kicks in.
            sunset = date.fromisoformat(spec["effective_until"])
            if date.today() >= sunset:
                return False

        return True

    @abstractmethod
    def validate(self, product, declarations: Dict[str, List[ExtractedDeclaration]]) -> RuleResult:
        """
        `declarations` is field_name -> list of ExtractedDeclaration rows
        for that product (one per source image where it was found), as
        built by engine.py's `_group_declarations_by_field`.
        """
        raise NotImplementedError

    # -- shared helpers available to all rule subclasses ---------------

    @staticmethod
    def best_declaration(rows: List[ExtractedDeclaration]) -> Optional[ExtractedDeclaration]:
        """Highest-confidence row for a field, or None if the field wasn't found."""
        if not rows:
            return None
        return max(rows, key=lambda d: d.confidence)

    @staticmethod
    def confidence_band(value: float) -> str:
        if value >= 0.85:
            return "HIGH"
        if value >= 0.6:
            return "MEDIUM"
        return "LOW"

    @staticmethod
    def evidence_from_declaration(decl: ExtractedDeclaration) -> Optional[EvidenceRef]:
        source = decl.source_ocr_result
        if not source:
            return None
        return EvidenceRef(
            product_image_id=source.product_image_id,
            bbox=source.bbox,
            ocr_text=source.text,
            confidence=source.confidence,
        )
