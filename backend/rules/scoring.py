"""
rules/scoring.py
-------------------
Explainable, deterministic compliance score (Section 15). Explicitly
NOT a legal verdict — a software-generated prioritization indicator for
triage. Kept as simple arithmetic so every point lost is traceable to a
specific violation, which is the whole point of "explainable" here.
"""
from dataclasses import dataclass
from typing import List

from evidence.models import Violation

_SEVERITY_PENALTY = {
    Violation.Severity.CRITICAL: 30,
    Violation.Severity.HIGH: 15,
    Violation.Severity.MEDIUM: 8,
    Violation.Severity.LOW: 3,
    # REVIEW_REQUIRED findings are uncertain by definition — penalize
    # lightly so they nudge the score down without being treated as
    # confirmed non-compliance.
    Violation.Severity.REVIEW_REQUIRED: 4,
}

STATUS_COMPLIANT = "COMPLIANT"
STATUS_REVIEW_REQUIRED = "REVIEW_REQUIRED"
STATUS_NON_COMPLIANT = "NON_COMPLIANT"


@dataclass
class ScoreBreakdown:
    score: int
    status: str  # STATUS_* constant
    deductions: List[dict]  # [{"violation_id":.., "field":.., "severity":.., "points": int}]


def compute_compliance_score(violations: List[Violation]) -> ScoreBreakdown:
    score = 100
    deductions = []

    for v in violations:
        # Reviewer-dismissed findings shouldn't count against the score.
        if v.human_review_status in (Violation.ReviewStatus.REJECTED, Violation.ReviewStatus.FALSE_POSITIVE):
            continue
        penalty = _SEVERITY_PENALTY.get(v.severity, 5)
        score -= penalty
        deductions.append({
            "violation_id": v.id,
            "field": v.field,
            "severity": v.severity,
            "points": penalty,
        })

    score = max(0, min(100, score))

    # Status is purely a function of the final score — simple, predictable,
    # and always consistent with the number shown next to it (no separate
    # severity-based override to reason about).
    if score >= 80:
        status = STATUS_COMPLIANT
    elif score >= 70:
        status = STATUS_REVIEW_REQUIRED
    else:
        status = STATUS_NON_COMPLIANT

    return ScoreBreakdown(score=score, status=status, deductions=deductions)
