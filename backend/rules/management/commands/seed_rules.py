"""
python manage.py seed_rules

Populates LegalRule rows for every rule class currently implemented.
Idempotent (update_or_create) so it's safe to re-run after editing
metadata. This is the ONLY place legal text/reference/dates are entered
— keep it as the single source of truth rather than duplicating rule
metadata elsewhere.

IMPORTANT: `legal_text_summary`/`legal_reference` here are working
summaries for an MVP build, not verified final legal wording. Confirm
current text against https://doca.gov.in/lm-ebook/ and the specific
gazette notifications before any real enforcement use — see the
CRITICAL INSTRUCTIONS in the original project brief.
"""
from django.core.management.base import BaseCommand

from rules.models import LegalRule
from rules.engine import CONFLICT_RULE_ID


RULES = [
    dict(
        rule_id="LM-DECL-001",
        code_ref="rules.declaration_rules.ProductNamePresenceRule",
        title="Product / generic name must be declared",
        category=LegalRule.Category.DECLARATION,
        severity_default=LegalRule.Severity.HIGH,
        legal_text_summary="\"The common or generic names of the commodity contained in the package "
                            "and in case of packages with more than one product, the name and number "
                            "or quantity of each product\" (verified text, Rule 6(1)(b)).",
        legal_reference="Legal Metrology (Packaged Commodities) Rules, 2011, Rule 6(1)(b)",
        condition_spec={},
    ),
    dict(
        rule_id="LM-MFR-001",
        code_ref="rules.declaration_rules.ManufacturerPackerImporterPresenceRule",
        title="Manufacturer / packer / importer name and address must be declared",
        category=LegalRule.Category.DECLARATION,
        severity_default=LegalRule.Severity.CRITICAL,
        legal_text_summary="\"The name and address of the manufacturer, or where the manufacturer is not "
                            "the packer, the name and address of the manufacturer and packer and for any "
                            "imported package the name and address of the importer shall be mentioned\" "
                            "(verified text, Rule 6(1)(a)). If multiple names/addresses appear, the "
                            "deemed manufacturer's details govern for enforcement purposes (Explanation I).",
        legal_reference="Legal Metrology (Packaged Commodities) Rules, 2011, Rule 6(1)(a)",
        condition_spec={},
    ),
    dict(
        rule_id="LM-CC-001",
        code_ref="rules.declaration_rules.ConsumerCarePresenceRule",
        title="Consumer care details must be declared",
        category=LegalRule.Category.DECLARATION,
        severity_default=LegalRule.Severity.HIGH,
        legal_text_summary="\"Every package shall bear the name, address, telephone number, e-mail address "
                            "of the person who can be or the office which can be contacted, in case of "
                            "consumer complaints\" (verified text, Rule 6(2), as substituted by "
                            "G.S.R. 385(E) dated 14.5.2015, w.e.f. 1.1.2016).",
        legal_reference="Legal Metrology (Packaged Commodities) Rules, 2011, Rule 6(2)",
        notification_number="G.S.R. 385(E) (substitution)",
        condition_spec={},
    ),
    dict(
        rule_id="LM-QTY-001",
        code_ref="rules.quantity_rules.NetQuantityPresenceRule",
        title="Net quantity must be declared in standard units",
        category=LegalRule.Category.NET_QUANTITY,
        severity_default=LegalRule.Severity.HIGH,
        legal_text_summary="Net quantity must be declared in standard units of weight, measure, or number "
                            "under Rule 6(1). Exact sub-clause letter and unit-standardization detail "
                            "(Rule 8) not independently re-verified in this pass — confirm before "
                            "relying on unit-format enforcement specifically.",
        legal_reference="Legal Metrology (Packaged Commodities) Rules, 2011, Rule 6(1)/Rule 8",
        condition_spec={},
    ),
    dict(
        rule_id="LM-MRP-001",
        code_ref="rules.mrp_rules.MRPPresenceRule",
        title="MRP must be declared, inclusive of all taxes",
        category=LegalRule.Category.MRP,
        severity_default=LegalRule.Severity.HIGH,
        legal_text_summary="MRP declaration required under Rule 6(1); Rule 6(3) additionally permits a "
                            "sticker ONLY to reduce a previously declared MRP (never to raise it), and the "
                            "revised lower MRP sticker must not cover the original manufacturer/packer MRP "
                            "declaration (verified text, Rule 6(3)).",
        legal_reference="Legal Metrology (Packaged Commodities) Rules, 2011, Rule 6(1)/6(3)",
        condition_spec={},
    ),
    dict(
        rule_id="LM-DATE-001",
        code_ref="rules.date_rules.ManufacturingOrPackingDatePresenceRule",
        title="Month and year of manufacture/packing must be declared",
        category=LegalRule.Category.DATE,
        severity_default=LegalRule.Severity.HIGH,
        legal_text_summary="\"The month and year in which the commodity is manufactured or pre-packed or "
                            "imported shall be mentioned\" (verified text, Rule 6(1)(d)). Food articles are "
                            "instead governed by the Prevention of Food Adulteration Act, 1954 provisions "
                            "(proviso to 6(1)(d)) — this MVP does not yet branch on that exemption for FOOD "
                            "category products. Rule 6(10) separately exempts e-commerce listings from this "
                            "specific declaration (see condition_spec) while still requiring all other Rule "
                            "6(1) declarations on the listing.",
        legal_reference="Legal Metrology (Packaged Commodities) Rules, 2011, Rule 6(1)(d)",
        # Rule 6(10): e-commerce entities must show all Rule 6(1) declarations
        # EXCEPT month/year of manufacture — so this rule shouldn't apply to
        # ECOMMERCE-sourced products.
        condition_spec={"source_not_in": ["ECOMMERCE"]},
    ),
    dict(
        rule_id="LM-COO-001",
        code_ref="rules.country_origin_rules.CountryOfOriginPresenceRule",
        title="Country of origin must be declared for imported products",
        category=LegalRule.Category.COUNTRY_OF_ORIGIN,
        severity_default=LegalRule.Severity.CRITICAL,
        legal_text_summary="Country of origin declaration required for imported products under Rule 6(1) "
                            "(confirmed as a Rule 6(1) declaration item by secondary sources; exact "
                            "sub-clause letter not independently re-verified in this pass).",
        legal_reference="Legal Metrology (Packaged Commodities) Rules, 2011, Rule 6(1)",
        condition_spec={"is_imported": True},
    ),
    dict(
        rule_id="LM-FONT-001",
        code_ref="rules.font_rules.FontSizeReadabilityRule",
        title="Declared text must meet minimum readable height where measurable",
        category=LegalRule.Category.FONT_READABILITY,
        severity_default=LegalRule.Severity.MEDIUM,
        legal_text_summary="LMPC Rules prescribe minimum numeral/letter height for certain declarations "
                            "(varying by package size tier). This MVP applies a single placeholder threshold "
                            "(1.0mm) rather than the tiered table, and ONLY evaluates it when the inspector "
                            "has supplied a reference scale — otherwise it correctly reports the physical "
                            "size as undetermined rather than guessing. Verify the tiered thresholds against "
                            "the current Rule 7/8 wording before relying on the PASS/FAIL outcome operationally.",
        legal_reference="LMPC Rules 2011, Rule 7/8 (numeral/letter height requirements)",
        condition_spec={"min_height_mm": 1.0, "target_fields": ["mrp", "net_quantity"]},
    ),
    dict(
        rule_id="LM-PLACE-001",
        code_ref="rules.placement_rules.PlacementVisibilityRule",
        title="Mandatory declarations must be fully visible within the captured image",
        category=LegalRule.Category.PLACEMENT,
        severity_default=LegalRule.Severity.LOW,
        legal_text_summary="Not a standalone legal clause — an image-quality/evidence-sufficiency check. "
                            "Flags declarations whose OCR bounding box touches the edge of the frame as "
                            "possibly cut off, prompting re-capture or manual verification rather than "
                            "asserting a placement violation.",
        legal_reference="Internal evidence-sufficiency check (not a standalone LMPC clause)",
        condition_spec={"target_fields": ["mrp", "net_quantity", "manufacturer_name", "consumer_care"]},
    ),
    dict(
        rule_id="LM-ECOM-COO-001",
        code_ref="rules.country_origin_rules.EcommerceCountryOfOriginFilterRule",
        title="E-commerce listings of imported products must provide a country-of-origin filter",
        category=LegalRule.Category.ECOMMERCE,
        severity_default=LegalRule.Severity.HIGH,
        legal_text_summary="Every e-commerce entity selling imported products shall provide the product "
                            "listings of such imported products in a searchable and sortable filter "
                            "specifying the country of origin (verbatim text of inserted Rule 6(10A)). "
                            "NOTE: this exact wording was superseded by the Second Amendment Rules, 2026 "
                            "(G.S.R. 312(E), 27 Apr 2026), effective 1 Jul 2027 — see LM-ECOM-COO-002.",
        legal_reference="Legal Metrology (Packaged Commodities) Amendment Rules, 2026 — Rule 6(10A) (original text)",
        notification_number="G.S.R. 128(E)",
        effective_date="2026-07-01",
        condition_spec={
            "source_in": ["ECOMMERCE"], "is_imported": True,
            "effective_from": "2026-07-01", "effective_until": "2027-07-01",
        },
    ),
    dict(
        rule_id="LM-ECOM-COO-002",
        code_ref="rules.country_origin_rules.EcommerceCountryOfOriginFilterRule",
        title="E-commerce listings of imported products must provide a country-of-origin filter (expanded, 2027)",
        category=LegalRule.Category.ECOMMERCE,
        severity_default=LegalRule.Severity.HIGH,
        legal_text_summary="Substituted sub-rule (10A): every e-commerce entity OFFERING FOR SALE any imported "
                            "product shall, with effect from 1 July 2027, ensure the product listing contains a "
                            "searchable and sortable filter specifying the country of origin. Broader than the "
                            "original wording ('selling' → 'offering for sale'), which may capture listings not "
                            "yet actually sold. Reuses the same check logic as LM-ECOM-COO-001 — only the legal "
                            "metadata/dates differ, demonstrating the versioned-rule pattern for amendments that "
                            "don't change the underlying compliance test.",
        legal_reference="Legal Metrology (Packaged Commodities) Second Amendment Rules, 2026 — Rule 6(10A) (substituted text)",
        notification_number="G.S.R. 312(E)",
        effective_date="2027-07-01",
        condition_spec={"source_in": ["ECOMMERCE"], "is_imported": True, "effective_from": "2027-07-01"},
    ),
    dict(
        rule_id=CONFLICT_RULE_ID,
        code_ref="rules.conflict.ConflictDetector",  # not instantiated via code_ref path; reserved metadata row
        title="Cross-image consistency check",
        category=LegalRule.Category.DECLARATION,
        severity_default=LegalRule.Severity.HIGH,
        legal_text_summary="Declarations must be consistent across all images of the same package. "
                            "A mismatch does not itself prove a violation — it requires human review "
                            "to determine which value (if any) is correct.",
        legal_reference="Internal consistency check (not a standalone LMPC clause)",
        condition_spec={},
    ),
]

# Example of the pan-masala exemption pattern (Section 8's conditionality
# requirement) — commented out rather than seeded, because it modifies
# the applicability of a *specific* Rule 26(a) declaration check that
# this MVP hasn't implemented yet. Uncomment and adapt once that rule
# exists, using condition_spec={"category_not_in": ["PAN_MASALA"]} on
# the Rule 26(a)-equivalent LegalRule row, with legal_reference citing
# G.S.R. 881(E) (2 Dec 2025, in force 1 Feb 2026).


class Command(BaseCommand):
    help = "Seed/update LegalRule rows for the currently implemented rule set."

    def handle(self, *args, **options):
        created, updated = 0, 0
        for spec in RULES:
            obj, was_created = LegalRule.objects.update_or_create(
                rule_id=spec["rule_id"],
                defaults={k: v for k, v in spec.items() if k != "rule_id"},
            )
            created += int(was_created)
            updated += int(not was_created)

        # Link the superseded e-commerce rule to its replacement now that
        # both rows exist (superseded_by is a self-FK, so the target must
        # already be in the DB).
        try:
            old_rule = LegalRule.objects.get(rule_id="LM-ECOM-COO-001")
            new_rule = LegalRule.objects.get(rule_id="LM-ECOM-COO-002")
            old_rule.superseded_by = new_rule
            old_rule.save(update_fields=["superseded_by"])
        except LegalRule.DoesNotExist:
            pass

        self.stdout.write(self.style.SUCCESS(f"Seeded rules: {created} created, {updated} updated."))
