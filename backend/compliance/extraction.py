"""
compliance/extraction.py
--------------------------
Turns raw OCR text blocks into normalized declaration fields (Section 6
of the master spec). Deterministic regex + keyword + fuzzy matching —
deliberately NOT an ML/NLP black box, because these values feed the
legal rule engine and need to stay auditable ("why did the system read
this as the MRP?" must have a traceable answer).

Usage (wired into the Celery task in the pipeline step):

    extractor = DeclarationExtractor()
    for block in ocr_blocks:
        for match in extractor.extract_from_line(block.text):
            # match.field_name, match.value_raw, match.value_normalized, match.normalized_json
            ...
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from typing import List, Optional

from rapidfuzz import fuzz

from compliance.models import DeclarationField


@dataclass
class FieldMatch:
    field_name: str
    value_raw: str
    value_normalized: str = ""
    normalized_json: Optional[dict] = None
    match_method: str = "REGEX"  # REGEX | FUZZY | HEURISTIC


@dataclass
class OCRLineInput:
    """Minimal view of an OCRResult that infer_product_name() needs —
    decoupled from the Django model so extraction.py stays independently
    unit-testable without a DB."""
    text: str
    bbox: List[int]
    confidence: float
    ocr_result_id: int


@dataclass
class ProductNameInference:
    match: FieldMatch
    ocr_result_id: int
    confidence: float


# --- Keyword variants (Section 6: "MRP" / "M.R.P." / "Maximum Retail Price" / etc.) ---
# Includes Hindi/Punjabi common-usage terms (Section 7: multi-language OCR
# architecture). These are best-effort common translations for keyword
# matching, NOT verified against packaging-industry standard terminology —
# a native-speaker/linguistic review is recommended before relying on the
# Hindi/Punjabi matching in a real enforcement deployment.

FIELD_KEYWORDS = {
    DeclarationField.MRP: [
        "mrp", "m.r.p", "maximum retail price", "max retail price", "max. retail price",
        "एमआरपी", "अधिकतम खुदरा मूल्य",  # Hindi
        "ਵੱਧ ਤੋਂ ਵੱਧ ਪਰਚੂਨ ਕੀਮਤ",  # Punjabi
    ],
    DeclarationField.NET_QUANTITY: [
        "net qty", "net quantity", "net wt", "net weight", "net volume", "net vol",
        "निवल मात्रा", "शुद्ध मात्रा",  # Hindi
        "ਸ਼ੁੱਧ ਮਾਤਰਾ",  # Punjabi
    ],
    DeclarationField.MANUFACTURER_NAME: [
        "manufactured by", "mfd by", "mfd. by", "manufacturer",
        "निर्माता",  # Hindi
        "ਨਿਰਮਾਤਾ",  # Punjabi
    ],
    DeclarationField.PACKER_NAME: ["packed by", "packer", "पैकर", "ਪੈਕਰ"],
    DeclarationField.IMPORTER_NAME: ["imported by", "importer", "आयातक", "ਦਰਾਮਦਕਾਰ"],
    DeclarationField.MANUFACTURING_DATE: ["mfg date", "mfg. date", "manufacturing date", "date of mfg", "mfd date"],
    DeclarationField.PACKING_DATE: ["packing date", "pkd date", "date of packing"],
    DeclarationField.CONSUMER_CARE: [
        "customer care", "consumer care", "care no", "helpline",
        "ग्राहक सेवा",  # Hindi
        "ਗਾਹਕ ਸੇਵਾ",  # Punjabi
    ],
    DeclarationField.COUNTRY_OF_ORIGIN: [
        "country of origin", "made in", "origin",
        "मूल देश",  # Hindi
        "ਮੂਲ ਦੇਸ਼",  # Punjabi
    ],
    DeclarationField.BATCH_NUMBER: ["batch no", "batch number", "lot no", "b.no"],
}

FUZZY_MATCH_THRESHOLD = 82  # rapidfuzz partial_ratio score (0-100)

# --- Value-shape regexes -----------------------------------------------

_MRP_VALUE_RE = re.compile(r"(?:rs\.?|inr|₹)\s*([0-9]+(?:[.,][0-9]{1,2})?)", re.IGNORECASE)
_QTY_VALUE_RE = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(kg|g|gm|gms|l|ltr|litre|litres|ml|mg|pcs|piece|pieces)", re.IGNORECASE)
_DATE_VALUE_RE = re.compile(
    r"(?:(\d{1,2})[/\-])?(\d{1,2})[/\-](\d{2,4})"  # DD/MM/YYYY or MM/YYYY
    r"|([A-Za-z]{3,9})[\s\-](\d{4})"                # Month YYYY
)
_PHONE_RE = re.compile(r"(?:\+91[\s\-]?)?[6-9]\d{9}|1800[\s\-]?\d{3}[\s\-]?\d{4}")
_EMAIL_RE = re.compile(r"[\w.\-]+@[\w\-]+\.[a-zA-Z]{2,}")

_QTY_UNIT_NORMALIZE = {
    "kg": "kg", "g": "g", "gm": "g", "gms": "g",
    "l": "l", "ltr": "l", "litre": "l", "litres": "l",
    "ml": "ml", "mg": "mg", "pcs": "pcs", "piece": "pcs", "pieces": "pcs",
}

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
}


class DeclarationExtractor:
    """Stateless extractor — one instance can be reused across a whole scan."""

    def extract_from_line(self, text: str) -> List[FieldMatch]:
        matches: List[FieldMatch] = []
        lower = text.lower()

        for field_name, keywords in FIELD_KEYWORDS.items():
            matched_keyword = self._find_keyword(lower, keywords)
            if not matched_keyword:
                continue
            match = self._build_match(field_name, text, matched_keyword)
            if match:
                matches.append(match)

        # Country-of-origin, consumer care (phone/email) can appear without
        # an exact keyword match (e.g. just a phone number line near "care")
        if not matches:
            matches.extend(self._extract_unlabelled_signals(text))

        return matches

    def infer_product_name(
        self, ocr_lines: List["OCRLineInput"], already_claimed_texts: set
    ) -> Optional["ProductNameInference"]:
        """
        Heuristic fallback for product name (Section 6/9), which — unlike
        MRP/quantity/dates — has no reliable keyword to anchor on; on real
        packaging it's usually just the largest/topmost text on the front
        panel. This MVP doesn't have per-character font metrics, so it uses
        position (topmost line on a FRONT image) as a proxy, and explicitly
        downgrades confidence since this is inferred, not keyword-matched —
        the resulting ExtractedDeclaration is honestly weaker evidence than
        a labelled field.

        `ocr_lines` should already be restricted by the caller to FRONT-image
        OCR results. Returns None if nothing plausible is found (e.g. every
        line already claimed by another field, or every candidate looks like
        a price/date/number-only string rather than a name).
        """
        candidates = [
            line for line in ocr_lines
            if line.text.strip() and line.text not in already_claimed_texts
            and not self._looks_like_non_name(line.text)
        ]
        if not candidates:
            return None

        # Topmost (smallest y_min) candidate — closest to how a human eye
        # finds a product's name on a front label.
        best = min(candidates, key=lambda l: l.bbox[1] if l.bbox else 0)
        downgraded_confidence = round(best.confidence * 0.75, 3)
        match = FieldMatch(
            field_name=DeclarationField.PRODUCT_NAME,
            value_raw=best.text,
            value_normalized=best.text.strip(),
            match_method="HEURISTIC",
        )
        return ProductNameInference(match=match, ocr_result_id=best.ocr_result_id, confidence=downgraded_confidence)

    @staticmethod
    def _looks_like_non_name(text: str) -> bool:
        """Filters out lines that are clearly not a product name — pure
        numbers, currency amounts, dates, phone numbers — so the topmost-line
        heuristic doesn't accidentally grab an MRP or date line that happened
        to have no recognized keyword."""
        stripped = text.strip()
        if not stripped:
            return True
        if _MRP_VALUE_RE.search(stripped) or _DATE_VALUE_RE.search(stripped) or _PHONE_RE.search(stripped):
            return True
        alpha_chars = sum(1 for c in stripped if c.isalpha())
        return alpha_chars < 2  # mostly digits/symbols, unlikely to be a name

    # -- keyword matching (exact substring, then fuzzy fallback) --------

    def _find_keyword(self, lower_text: str, keywords: List[str]) -> Optional[str]:
        for kw in keywords:
            if kw in lower_text:
                return kw
        # fuzzy fallback for OCR noise, e.g. "MRP" misread as "M R P"
        for kw in keywords:
            if fuzz.partial_ratio(kw, lower_text) >= FUZZY_MATCH_THRESHOLD:
                return kw
        return None

    def _build_match(self, field_name: str, text: str, matched_keyword: str) -> Optional[FieldMatch]:
        method = "REGEX" if matched_keyword in text.lower() else "FUZZY"

        if field_name == DeclarationField.MRP:
            return self._extract_mrp(text, method)
        if field_name == DeclarationField.NET_QUANTITY:
            return self._extract_quantity(text, method)
        if field_name in (DeclarationField.MANUFACTURING_DATE, DeclarationField.PACKING_DATE):
            return self._extract_date(field_name, text, method)
        if field_name == DeclarationField.CONSUMER_CARE:
            return self._extract_consumer_care(text, method)
        if field_name == DeclarationField.COUNTRY_OF_ORIGIN:
            return self._extract_country_of_origin(text, method)
        if field_name in (
            DeclarationField.MANUFACTURER_NAME,
            DeclarationField.PACKER_NAME,
            DeclarationField.IMPORTER_NAME,
        ):
            return self._extract_entity_name_address(field_name, text, matched_keyword, method)
        if field_name == DeclarationField.BATCH_NUMBER:
            return self._extract_batch_number(text, method)

        return FieldMatch(field_name=field_name, value_raw=text, match_method=method)

    # -- per-field extractors -------------------------------------------

    def _extract_mrp(self, text: str, method: str) -> Optional[FieldMatch]:
        m = _MRP_VALUE_RE.search(text)
        if not m:
            return FieldMatch(field_name=DeclarationField.MRP, value_raw=text, match_method=method)
        raw_amount = m.group(1).replace(",", "")
        try:
            amount = float(raw_amount)
        except ValueError:
            return FieldMatch(field_name=DeclarationField.MRP, value_raw=text, match_method=method)
        return FieldMatch(
            field_name=DeclarationField.MRP,
            value_raw=text,
            value_normalized=f"₹{amount:.2f}",
            normalized_json={"currency": "INR", "amount": amount},
            match_method=method,
        )

    def _extract_quantity(self, text: str, method: str) -> Optional[FieldMatch]:
        m = _QTY_VALUE_RE.search(text)
        if not m:
            return FieldMatch(field_name=DeclarationField.NET_QUANTITY, value_raw=text, match_method=method)
        value = float(m.group(1))
        unit_raw = m.group(2).lower()
        unit = _QTY_UNIT_NORMALIZE.get(unit_raw, unit_raw)
        return FieldMatch(
            field_name=DeclarationField.NET_QUANTITY,
            value_raw=text,
            value_normalized=f"{value:g} {unit}",
            normalized_json={"value": value, "unit": unit},
            match_method=method,
        )

    def _extract_date(self, field_name: str, text: str, method: str) -> Optional[FieldMatch]:
        m = _DATE_VALUE_RE.search(text)
        if not m:
            return FieldMatch(field_name=field_name, value_raw=text, match_method=method)

        parsed: Optional[date] = None
        if m.group(4) and m.group(5):
            month_name = m.group(4)[:3].lower()
            month = _MONTHS.get(month_name)
            year = int(m.group(5))
            if month:
                parsed = date(year, month, 1)
        else:
            day_grp, month_grp, year_grp = m.group(1), m.group(2), m.group(3)
            try:
                year = int(year_grp)
                if year < 100:
                    year += 2000
                month = int(month_grp)
                day = int(day_grp) if day_grp else 1
                if 1 <= month <= 12:
                    parsed = date(year, month, day if day_grp else 1)
            except (ValueError, TypeError):
                parsed = None

        if parsed is None:
            return FieldMatch(field_name=field_name, value_raw=text, match_method=method)

        return FieldMatch(
            field_name=field_name,
            value_raw=text,
            value_normalized=parsed.isoformat(),
            normalized_json={"iso_date": parsed.isoformat(), "day_known": bool(m.group(1))},
            match_method=method,
        )

    def _extract_consumer_care(self, text: str, method: str) -> Optional[FieldMatch]:
        phone = _PHONE_RE.search(text)
        email = _EMAIL_RE.search(text)
        if not phone and not email:
            return FieldMatch(field_name=DeclarationField.CONSUMER_CARE, value_raw=text, match_method=method)
        normalized = {}
        if phone:
            normalized["phone"] = phone.group(0)
        if email:
            normalized["email"] = email.group(0)
        return FieldMatch(
            field_name=DeclarationField.CONSUMER_CARE,
            value_raw=text,
            value_normalized=", ".join(normalized.values()),
            normalized_json=normalized,
            match_method=method,
        )

    def _extract_country_of_origin(self, text: str, method: str) -> Optional[FieldMatch]:
        # Take whatever follows the matched keyword phrase as the country value.
        m = re.search(r"(?:country of origin|made in|origin)\s*[:\-]?\s*(.+)", text, re.IGNORECASE)
        value = m.group(1).strip() if m else text
        return FieldMatch(
            field_name=DeclarationField.COUNTRY_OF_ORIGIN,
            value_raw=text,
            value_normalized=value,
            match_method=method,
        )

    def _extract_entity_name_address(
        self, field_name: str, text: str, matched_keyword: str, method: str
    ) -> Optional[FieldMatch]:
        # Strip the keyword prefix; treat the remainder as "name, address" —
        # a real implementation would split name vs address more carefully,
        # this MVP keeps them joined and lets an officer split/correct via
        # the manual-edit path (ExtractedDeclaration.is_manually_edited).
        pattern = re.escape(matched_keyword)
        remainder = re.sub(pattern, "", text, flags=re.IGNORECASE).strip(" :.-")
        return FieldMatch(
            field_name=field_name,
            value_raw=text,
            value_normalized=remainder or text,
            match_method=method,
        )

    def _extract_batch_number(self, text: str, method: str) -> Optional[FieldMatch]:
        m = re.search(r"(?:batch no|batch number|lot no|b\.no)\s*[:\-]?\s*([A-Za-z0-9\-]+)", text, re.IGNORECASE)
        value = m.group(1) if m else text
        return FieldMatch(
            field_name=DeclarationField.BATCH_NUMBER,
            value_raw=text,
            value_normalized=value,
            match_method=method,
        )

    def _extract_unlabelled_signals(self, text: str) -> List[FieldMatch]:
        """Catch consumer-care phone/email even without a 'care' keyword nearby."""
        matches: List[FieldMatch] = []
        phone = _PHONE_RE.search(text)
        email = _EMAIL_RE.search(text)
        if phone or email:
            normalized = {}
            if phone:
                normalized["phone"] = phone.group(0)
            if email:
                normalized["email"] = email.group(0)
            matches.append(
                FieldMatch(
                    field_name=DeclarationField.CONSUMER_CARE,
                    value_raw=text,
                    value_normalized=", ".join(normalized.values()),
                    normalized_json=normalized,
                    match_method="FUZZY",
                )
            )
        return matches
