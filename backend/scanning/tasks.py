"""
scanning/tasks.py
-------------------
The async pipeline that ties preprocessing → OCR → extraction together
(Section 3's 7 processing stages, minus rule-engine/report generation
which are added in the next two build steps and hooked in at the marked
extension point below).

`run_scan_pipeline` is a plain function (not decorated) so it can be
called synchronously in tests/management commands without a Celery
worker running; `run_scan_pipeline_task` is the thin Celery wrapper the
API layer will actually enqueue.
"""
from __future__ import annotations

import logging
import os

from django.conf import settings
from django.core.files import File
from django.utils import timezone

from celery import shared_task

from scanning.models import Scan
from scanning import preprocessing
from ocr.services import get_ocr_service
from ocr.models import OCRResult
from compliance.extraction import DeclarationExtractor, OCRLineInput
from compliance.models import ExtractedDeclaration, DeclarationField
from products.models import ProductImage

logger = logging.getLogger(__name__)

# Rough weight of each stage for progress_pct — doesn't need to be exact,
# just monotonically increasing so the frontend progress bar looks sane.
_STAGE_PROGRESS = {
    Scan.Stage.QUEUED: 0,
    Scan.Stage.UPLOADING: 5,
    Scan.Stage.PREPROCESSING: 20,
    Scan.Stage.DETECTING_TEXT: 35,
    Scan.Stage.RUNNING_OCR: 55,
    Scan.Stage.EXTRACTING_DECLARATIONS: 75,
    Scan.Stage.APPLYING_RULES: 90,
    Scan.Stage.GENERATING_REPORT: 97,
    Scan.Stage.DONE: 100,
}

# Which OCR engine to use by default; overridable via Django settings so a
# deployment can flip to PADDLEOCR without touching code. Defaults to MOCK
# so this pipeline runs out of the box with zero extra native dependencies.
DEFAULT_OCR_ENGINE = getattr(settings, "OCR_ENGINE", "MOCK")


def _set_stage(scan: Scan, stage: str, error: str = "") -> None:
    scan.stage = stage
    scan.progress_pct = _STAGE_PROGRESS.get(stage, scan.progress_pct)
    if error:
        scan.error_message = error
    if stage in (Scan.Stage.DONE, Scan.Stage.FAILED):
        scan.finished_at = timezone.now()
    scan.save(update_fields=["stage", "progress_pct", "error_message", "finished_at"])


def run_scan_pipeline(scan_id: int) -> Scan:
    """
    The full pipeline for one Scan, run synchronously. Any exception is
    caught, recorded on the Scan as FAILED with a message, and re-raised
    only in DEBUG so Celery's retry/alerting can see it in production
    while local dev gets a normal traceback.
    """
    scan = Scan.objects.select_related("product").get(pk=scan_id)
    product = scan.product

    try:
        _set_stage(scan, Scan.Stage.PREPROCESSING)
        _preprocess_all_images(product)

        _set_stage(scan, Scan.Stage.DETECTING_TEXT)
        # For the MVP, PaddleOCR's own detector (or MockOCRService) handles
        # region detection as part of extract() — see ocr/services.py.
        # This stage exists as a distinct, visible step in the UI progress
        # bar per Section 3, even though no separate model call happens here.

        _set_stage(scan, Scan.Stage.RUNNING_OCR)
        ocr_service = get_ocr_service(DEFAULT_OCR_ENGINE)
        all_ocr_results = _run_ocr_on_all_images(product, ocr_service)

        _set_stage(scan, Scan.Stage.EXTRACTING_DECLARATIONS)
        _extract_declarations(product, all_ocr_results)

        _set_stage(scan, Scan.Stage.APPLYING_RULES)
        from rules.engine import RuleEngine
        score_breakdown = RuleEngine().run(product)
        logger.info(
            "Scan #%s rule engine result: score=%s status=%s",
            scan_id, score_breakdown.score, score_breakdown.status,
        )

        # Report generation (PDF/DOCX) is wired in during the "reports"
        # build step; GENERATING_REPORT is skipped for now and the scan
        # completes once compliance results are persisted.

        _set_stage(scan, Scan.Stage.DONE)
        return scan

    except Exception as exc:  # noqa: BLE001 — deliberately broad: any failure must not crash silently
        logger.exception("Scan #%s failed", scan_id)
        _set_stage(scan, Scan.Stage.FAILED, error=str(exc))
        if settings.DEBUG:
            raise
        return scan


def _preprocess_all_images(product) -> None:
    for image in product.images.all():
        if not image.original_file:
            continue
        source_path = image.original_file.path
        result = preprocessing.preprocess(source_path)

        processed_dir = os.path.join(settings.MEDIA_ROOT, "products", str(product.id), "processed")
        os.makedirs(processed_dir, exist_ok=True)
        out_filename = f"{image.id}_processed.jpg"
        out_path = os.path.join(processed_dir, out_filename)
        preprocessing.save_image(result.image, out_path)

        with open(out_path, "rb") as f:
            image.processed_file.save(out_filename, File(f), save=False)
        image.width_px = result.width_px
        image.height_px = result.height_px
        image.save(update_fields=["processed_file", "width_px", "height_px"])


def _run_ocr_on_all_images(product, ocr_service) -> dict:
    """Returns {product_image_id: [OCRResult, ...]}"""
    results_by_image = {}
    for image in product.images.all():
        source_path = (image.processed_file.path if image.processed_file else image.original_file.path)
        blocks = ocr_service.extract(source_path)

        saved_results = []
        for block in blocks:
            ocr_result = OCRResult.objects.create(
                product_image=image,
                engine=ocr_service.engine_name,
                language=block.language,
                text=block.text,
                confidence=block.confidence,
                bbox=block.bbox,
            )
            saved_results.append(ocr_result)
        results_by_image[image.id] = saved_results
    return results_by_image


def _extract_declarations(product, ocr_results_by_image: dict) -> None:
    extractor = DeclarationExtractor()
    claimed_texts = set()

    for image_id, ocr_results in ocr_results_by_image.items():
        for ocr_result in ocr_results:
            matches = extractor.extract_from_line(ocr_result.text)
            for match in matches:
                claimed_texts.add(ocr_result.text)
                ExtractedDeclaration.objects.create(
                    product=product,
                    field_name=match.field_name,
                    value_raw=match.value_raw,
                    value_normalized=match.value_normalized,
                    normalized_json=match.normalized_json,
                    source_ocr_result=ocr_result,
                    confidence=ocr_result.confidence,
                    extraction_method=match.match_method,
                )

    # Product name has no reliable keyword to anchor on (Section 6/9) — fall
    # back to the topmost-line heuristic on FRONT images, only if no
    # keyword-based match already found a product name for this product.
    already_has_name = ExtractedDeclaration.objects.filter(
        product=product, field_name=DeclarationField.PRODUCT_NAME
    ).exists()
    if not already_has_name:
        front_lines = []
        for image_id, ocr_results in ocr_results_by_image.items():
            image = ProductImage.objects.filter(pk=image_id).first()
            if image and image.image_type == ProductImage.ImageType.FRONT:
                front_lines.extend(
                    OCRLineInput(text=r.text, bbox=r.bbox, confidence=r.confidence, ocr_result_id=r.id)
                    for r in ocr_results
                )
        inference = extractor.infer_product_name(front_lines, claimed_texts)
        if inference:
            ExtractedDeclaration.objects.create(
                product=product,
                field_name=inference.match.field_name,
                value_raw=inference.match.value_raw,
                value_normalized=inference.match.value_normalized,
                normalized_json=inference.match.normalized_json,
                source_ocr_result_id=inference.ocr_result_id,
                confidence=inference.confidence,
                extraction_method=inference.match.match_method,
            )


@shared_task(bind=True, max_retries=2)
def run_scan_pipeline_task(self, scan_id: int):
    """Celery entrypoint. Enqueued by the /api/scan/ endpoint (API step)."""
    scan = run_scan_pipeline(scan_id)
    if scan.stage == Scan.Stage.FAILED and self.request.retries < self.max_retries:
        raise self.retry(countdown=5)
    return {"scan_id": scan_id, "stage": scan.stage}
