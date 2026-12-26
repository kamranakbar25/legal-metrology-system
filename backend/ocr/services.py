"""
ocr/services.py
----------------
OCRService abstraction (Section 5 of the master spec) so the engine can
be swapped per-deployment or per-image without touching the pipeline
code that calls it.

    OCRService
    ├── PaddleOCRService     — default; strong multi-script support
    ├── TesseractService     — fallback / lightweight alternative
    └── MockOCRService       — deterministic canned output for offline
                                dev, unit tests, and demo-stage safety
                                if venue wifi/OCR latency is a risk

Every implementation returns the same shape regardless of engine:
    OCRTextBlock(text, confidence, bbox, language)

so nothing downstream (extraction, rule engine) needs to know which
engine produced a result.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import List

logger = logging.getLogger(__name__)


@dataclass
class OCRTextBlock:
    text: str
    confidence: float          # 0.0 - 1.0
    bbox: List[int]            # [x_min, y_min, x_max, y_max]
    language: str = "en"


class OCRService(ABC):
    engine_name: str = "BASE"

    @abstractmethod
    def extract(self, image_path: str) -> List[OCRTextBlock]:
        """Run OCR on the image at `image_path` and return text blocks."""
        raise NotImplementedError


class PaddleOCRService(OCRService):
    """
    Default engine. PaddleOCR's own detector produces word/line boxes
    directly, so no separate YOLO/MSER region-detection step is needed
    for the MVP (see Section F of the architecture blueprint).

    The `paddleocr` package is a heavy, optional dependency — imported
    lazily inside __init__ so the rest of the codebase (and tests using
    MockOCRService) doesn't require it to be installed.

    IMPLEMENTATION NOTE: PaddleOCR 3.x (the version this was built/tested
    against) downloads its model weights on first use from an external
    model hoster (HuggingFace/ModelScope/AIStudio/BOS). In network-
    restricted environments (e.g. this project's sandboxed build/test
    environment, or a locked-down production network) that download will
    fail with "No available model hosting platforms detected" even
    though the package itself imports and constructs correctly — this
    was verified: import succeeds, PaddleOCR(lang=...) constructs
    successfully, and only the actual .predict() call fails without
    model-hoster access. Before relying on this in production, either
    (a) pre-download the model weights on a machine with network access
    and set PADDLEOCR model dirs to the local path, or (b) confirm the
    deployment network allows the model hoster domains above.
    """
    engine_name = "PADDLEOCR"

    def __init__(self, lang: str = "en"):
        try:
            from paddleocr import PaddleOCR
        except ImportError as exc:
            raise ImportError(
                "paddleocr is not installed. Install it with "
                "`pip install paddleocr paddlepaddle`, or use MockOCRService/"
                "TesseractService instead."
            ) from exc
        self._lang = lang
        # use_doc_orientation_classify/use_doc_unwarping/use_textline_orientation
        # disabled: they pull in extra models beyond the core detector+recognizer,
        # which just adds more model-hoster dependency for marginal MVP benefit.
        self._reader = PaddleOCR(
            lang=lang,
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
        )

    def extract(self, image_path: str) -> List[OCRTextBlock]:
        results = self._reader.predict(image_path)
        blocks: List[OCRTextBlock] = []
        for res in results:
            # PaddleOCR 3.x's predict() yields result objects exposing a
            # dict-like .json (or being dict-like themselves depending on
            # patch version) with 'rec_texts' / 'rec_scores' / 'rec_polys'
            # (or 'dt_polys') keys. Handled defensively across both shapes
            # since this couldn't be exercised end-to-end in this sandbox
            # (see class docstring) — verify against your installed
            # version with a quick local smoke test before production use.
            data = res.json if hasattr(res, "json") else res
            if isinstance(data, dict) and "res" in data:
                data = data["res"]
            texts = data.get("rec_texts", [])
            scores = data.get("rec_scores", [])
            polys = data.get("rec_polys", data.get("dt_polys", []))
            for text, score, poly in zip(texts, scores, polys):
                xs = [p[0] for p in poly]
                ys = [p[1] for p in poly]
                bbox = [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))]
                blocks.append(OCRTextBlock(text=text, confidence=float(score), bbox=bbox, language=self._lang))
        return blocks


class TesseractService(OCRService):
    """
    Fallback engine. Uses pytesseract's image_to_data for per-word boxes
    + confidences, grouped into lines for more useful text blocks.
    """
    engine_name = "TESSERACT"

    def __init__(self, lang: str = "eng"):
        try:
            import pytesseract  # noqa: F401
        except ImportError as exc:
            raise ImportError(
                "pytesseract is not installed. Install it with `pip install pytesseract` "
                "and ensure the tesseract binary is available on PATH."
            ) from exc
        self._lang = lang

    def extract(self, image_path: str) -> List[OCRTextBlock]:
        import pytesseract
        from PIL import Image

        image = Image.open(image_path)
        data = pytesseract.image_to_data(
            image, lang=self._lang, output_type=pytesseract.Output.DICT
        )

        blocks: List[OCRTextBlock] = []
        n = len(data["text"])
        # Group words into lines using (block_num, par_num, line_num) keys
        lines: dict = {}
        for i in range(n):
            word = data["text"][i].strip()
            if not word:
                continue
            conf_raw = data["conf"][i]
            try:
                conf = float(conf_raw) / 100.0
            except (ValueError, TypeError):
                continue
            if conf < 0:
                continue
            key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
            x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
            lines.setdefault(key, {"words": [], "confs": [], "boxes": []})
            lines[key]["words"].append(word)
            lines[key]["confs"].append(conf)
            lines[key]["boxes"].append((x, y, x + w, y + h))

        for line in lines.values():
            text = " ".join(line["words"])
            avg_conf = sum(line["confs"]) / len(line["confs"])
            xs_min = min(b[0] for b in line["boxes"])
            ys_min = min(b[1] for b in line["boxes"])
            xs_max = max(b[2] for b in line["boxes"])
            ys_max = max(b[3] for b in line["boxes"])
            blocks.append(
                OCRTextBlock(
                    text=text, confidence=avg_conf,
                    bbox=[xs_min, ys_min, xs_max, ys_max],
                    language=self._lang,
                )
            )
        return blocks


class MockOCRService(OCRService):
    """
    Deterministic canned output for local dev, unit tests, and as a
    demo-stage safety net if OCR latency/venue connectivity is a risk.
    Returns a fixed but *realistic* set of declaration lines so the rest
    of the pipeline (extraction → rule engine) can be exercised without
    a real OCR engine installed.
    """
    engine_name = "MOCK"

    _CANNED_LINES = [
        ("XYZ Biscuits", 0.97, [40, 20, 320, 60]),
        ("Net Qty: 200 g", 0.93, [40, 90, 260, 120]),
        ("MRP Rs. 45.00 (incl. of all taxes)", 0.90, [40, 140, 400, 170]),
        ("Mfd. by: ABC Foods Pvt Ltd, Sector 5, Ludhiana, Punjab", 0.88, [40, 190, 520, 220]),
        ("Mfg Date: 03/2026", 0.85, [40, 240, 220, 270]),
        ("Customer Care: 1800-123-4567, care@abcfoods.example", 0.82, [40, 290, 470, 320]),
        ("Country of Origin: India", 0.91, [40, 340, 300, 370]),
    ]

    def extract(self, image_path: str) -> List[OCRTextBlock]:
        logger.info("MockOCRService.extract called for %s (no real OCR performed)", image_path)
        return [
            OCRTextBlock(text=text, confidence=conf, bbox=bbox, language="en")
            for text, conf, bbox in self._CANNED_LINES
        ]


_ENGINE_REGISTRY = {
    "PADDLEOCR": PaddleOCRService,
    "TESSERACT": TesseractService,
    "MOCK": MockOCRService,
}


def get_ocr_service(engine: str = "MOCK", **kwargs) -> OCRService:
    """
    Factory used by the scanning pipeline. Defaults to MOCK so local
    dev/tests don't require heavy OCR dependencies; production deployments
    should set engine="PADDLEOCR" explicitly (e.g. via a settings value).
    """
    engine = (engine or "MOCK").upper()
    try:
        service_cls = _ENGINE_REGISTRY[engine]
    except KeyError:
        raise ValueError(f"Unknown OCR engine '{engine}'. Valid options: {list(_ENGINE_REGISTRY)}")
    return service_cls(**kwargs)
