"""
rules/engine.py
------------------
The orchestrator described in Section 8/E of the architecture blueprint.

RuleEngine.run(product):
  1. Groups the product's ExtractedDeclaration rows by field_name.
  2. For each active LegalRule, dynamically imports its code_ref class,
     checks applies_to(), runs validate(), persists a ComplianceCheck.
  3. Any NON_COMPLIANT/REVIEW_REQUIRED result also creates a Violation
     (+ Evidence rows from the RuleResult's evidence refs).
  4. Runs ConflictDetector across the same declarations and persists
     conflict findings the same way, tied to a reserved conflict rule.
  5. Computes and returns an explainable compliance score.

Never lets DB-configured fields (severity_default, condition_spec)
override a rule's own COMPLIANT/NON_COMPLIANT logic — those only affect
*whether* a rule runs and what severity a finding defaults to display,
never the pass/fail decision itself.
"""
from __future__ import annotations

import importlib
import logging
from collections import defaultdict
from typing import Dict, List

from django.db import transaction

from compliance.models import ExtractedDeclaration, ComplianceCheck
from evidence.models import Violation, Evidence
from products.models import ProductImage
from rules.models import LegalRule
from rules.base import RuleResult
from rules.conflict import ConflictDetector
from rules.scoring import compute_compliance_score, ScoreBreakdown

logger = logging.getLogger(__name__)

# Reserved rule_id for conflict findings — must exist as a LegalRule row
# (seeded by the seed_rules management command) so ComplianceCheck's FK
# to LegalRule stays satisfiable for conflict results too.
CONFLICT_RULE_ID = "LM-CONFLICT-001"


def _group_declarations_by_field(product) -> Dict[str, List[ExtractedDeclaration]]:
    grouped: Dict[str, List[ExtractedDeclaration]] = defaultdict(list)
    for decl in ExtractedDeclaration.objects.filter(product=product).select_related("source_ocr_result"):
        grouped[decl.field_name].append(decl)
    return grouped


def _import_rule_class(code_ref: str):
    module_path, class_name = code_ref.rsplit(".", 1)
    module = importlib.import_module(module_path)
    return getattr(module, class_name)


class RuleEngine:
    def run(self, product) -> ScoreBreakdown:
        declarations = _group_declarations_by_field(product)

        with transaction.atomic():
            self._run_legal_rules(product, declarations)
            self._run_conflict_detection(product, declarations)

        violations = list(
            Violation.objects.filter(compliance_check__product=product).select_related("compliance_check")
        )

        inspection = product.inspection
        inspection.mark_in_progress()
        # A re-scan can raise fresh PENDING violations on an inspection that
        # was previously auto-marked COMPLETED — reopen it in that case.
        if any(v.human_review_status == Violation.ReviewStatus.PENDING for v in violations):
            if inspection.status == inspection.Status.COMPLETED:
                inspection.status = inspection.Status.IN_PROGRESS
                inspection.save(update_fields=["status", "updated_at"])
        else:
            inspection.refresh_completion_status()

        return compute_compliance_score(violations)

    def _run_legal_rules(self, product, declarations) -> None:
        active_rules = LegalRule.objects.filter(is_active=True).exclude(rule_id=CONFLICT_RULE_ID)

        for legal_rule in active_rules:
            try:
                rule_cls = _import_rule_class(legal_rule.code_ref)
                rule_instance = rule_cls()
                rule_instance.legal_rule = legal_rule
            except (ImportError, AttributeError, ValueError) as exc:
                logger.error("Could not load rule class for %s (%s): %s", legal_rule.rule_id, legal_rule.code_ref, exc)
                continue

            if not rule_instance.applies_to(product, legal_rule):
                ComplianceCheck.objects.create(
                    product=product, rule=legal_rule,
                    status=ComplianceCheck.Status.NOT_APPLICABLE,
                    confidence="HIGH",
                    message="Rule not applicable to this product's category/attributes.",
                )
                continue

            try:
                result: RuleResult = rule_instance.validate(product, declarations)
            except Exception as exc:  # noqa: BLE001 — one bad rule must not kill the whole engine run
                logger.exception("Rule %s raised an exception during validate()", legal_rule.rule_id)
                result = RuleResult(
                    status="REVIEW_REQUIRED",
                    severity="REVIEW_REQUIRED",
                    confidence="LOW",
                    message=f"Rule evaluation failed internally ({exc}); manual review required.",
                )

            self._persist_result(product, legal_rule, result)

    def _run_conflict_detection(self, product, declarations) -> None:
        conflict_rule = LegalRule.objects.filter(rule_id=CONFLICT_RULE_ID, is_active=True).first()
        if conflict_rule is None:
            logger.warning("Conflict rule %s not found/active — skipping conflict detection. Run seed_rules.", CONFLICT_RULE_ID)
            return

        findings = ConflictDetector().detect(declarations)
        for finding in findings:
            result = ConflictDetector.to_rule_result(finding)
            self._persist_result(product, conflict_rule, result)

    def _persist_result(self, product, legal_rule: LegalRule, result: RuleResult) -> None:
        check = ComplianceCheck.objects.create(
            product=product,
            rule=legal_rule,
            status=result.status,
            confidence=result.confidence,
            message=result.message,
        )

        if result.status not in (ComplianceCheck.Status.NON_COMPLIANT, ComplianceCheck.Status.REVIEW_REQUIRED):
            return

        severity = result.severity if result.status == "NON_COMPLIANT" else "REVIEW_REQUIRED"
        violation = Violation.objects.create(
            compliance_check=check,
            field=result.field or legal_rule.category,
            description=result.message,
            severity=severity,
            confidence=result.confidence,
            recommended_action=result.recommended_action,
        )

        for ev in result.evidence:
            try:
                product_image = ProductImage.objects.get(pk=ev.product_image_id)
            except ProductImage.DoesNotExist:
                continue
            Evidence.objects.create(
                violation=violation,
                product_image=product_image,
                bbox=ev.bbox,
                ocr_text_snapshot=ev.ocr_text,
                confidence=ev.confidence,
            )
