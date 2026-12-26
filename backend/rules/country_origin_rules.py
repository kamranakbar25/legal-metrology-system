"""
rules/country_origin_rules.py
--------------------------------
Country-of-origin declaration check — conditional on `product.is_imported`
via `condition_spec: {"is_imported": true}` on the corresponding LegalRule
row, demonstrating the conditional-applicability pattern the spec
requires (Section 8: "make the rule conditional instead of applying a
generic rule to every product").
"""
from rules.base import BaseRule, RuleResult
from compliance.models import DeclarationField


class CountryOfOriginPresenceRule(BaseRule):
    rule_id = "LM-COO-001"

    # No custom applies_to() override needed — the DB row's
    # condition_spec = {"is_imported": true} handles it via BaseRule's
    # generic logic.

    def validate(self, product, declarations):
        rows = declarations.get(DeclarationField.COUNTRY_OF_ORIGIN, [])
        decl = self.best_declaration(rows)

        if decl is None:
            return RuleResult(
                status="NON_COMPLIANT",
                severity="CRITICAL",
                confidence="MEDIUM",
                field=DeclarationField.COUNTRY_OF_ORIGIN,
                message="Product is marked as imported but no country-of-origin declaration was detected.",
                recommended_action="Verify a clear image of the country-of-origin declaration was captured.",
            )

        band = self.confidence_band(decl.confidence)
        return RuleResult(
            status="COMPLIANT" if band != "LOW" else "REVIEW_REQUIRED",
            severity="REVIEW_REQUIRED" if band == "LOW" else "LOW",
            confidence=band,
            field=DeclarationField.COUNTRY_OF_ORIGIN,
            message=f"Country of origin detected: {decl.value_normalized}." if band != "LOW"
                    else "Country of origin detected with low confidence; verify manually.",
            evidence=[e for e in [self.evidence_from_declaration(decl)] if e],
        )


class EcommerceCountryOfOriginFilterRule(BaseRule):
    """
    Legal Metrology (Packaged Commodities) Amendment Rules, 2026
    (G.S.R. 128(E), dated 13 Feb 2026, in force 1 Jul 2026) inserted
    Rule 6(10A): e-commerce entities selling imported products must
    provide a searchable/sortable Country-of-Origin filter on listings.

    This checks the *listing metadata*, not a package photo — applies
    only to source == 'ECOMMERCE' && is_imported == True, via
    condition_spec on the DB row. For the MVP this is a structural
    input check (Section 13: manual/structured e-commerce data entry),
    not an OCR-derived finding, so it reads a simple boolean the
    inspector/API supplies rather than declarations.
    """
    rule_id = "LM-ECOM-COO-001"

    def validate(self, product, declarations):
        has_filter = getattr(product, "ecommerce_has_country_filter", None)

        if has_filter is None:
            return RuleResult(
                status="REVIEW_REQUIRED",
                severity="REVIEW_REQUIRED",
                confidence="LOW",
                field="ecommerce_country_of_origin_filter",
                message="Could not determine whether the listing provides a searchable/sortable "
                        "country-of-origin filter (Rule 6(10A)). Manual verification of the listing required.",
                recommended_action="Check the live listing page for a country-of-origin filter/sort option.",
            )

        if has_filter:
            return RuleResult(
                status="COMPLIANT",
                confidence="HIGH",
                field="ecommerce_country_of_origin_filter",
                message="Listing provides a searchable/sortable country-of-origin filter as required by Rule 6(10A).",
            )

        return RuleResult(
            status="NON_COMPLIANT",
            severity="HIGH",
            confidence="HIGH",
            field="ecommerce_country_of_origin_filter",
            message="Listing does not provide a searchable/sortable country-of-origin filter, "
                    "required for imported products under Rule 6(10A) (effective 1 Jul 2026).",
            recommended_action="Flag platform for non-compliance with Rule 6(10A) filter requirement.",
        )
