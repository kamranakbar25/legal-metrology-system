"""
scanning/preprocessing.py
--------------------------
OpenCV preprocessing for uploaded product images (Section 4 of the
master spec). Pure functions over numpy arrays so they're easy to unit
test without touching Django models or the filesystem.

IMPORTANT: the caller is responsible for keeping the *original* file
untouched (ProductImage.original_file) and writing this module's output
to ProductImage.processed_file — evidence integrity depends on that
separation, so this module never overwrites its input.
"""
from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class PreprocessResult:
    image: np.ndarray          # final processed image (BGR)
    width_px: int
    height_px: int
    was_deskewed: bool
    skew_angle_deg: float


def load_image(path: str) -> np.ndarray:
    # cv2.imread supports fewer formats than Pillow (no AVIF, limited HEIC,
    # etc.). Try OpenCV first (fastest path for common JPEG/PNG), and fall
    # back to Pillow — which can read AVIF/HEIC/etc. if the matching plugin
    # (e.g. pillow-avif-plugin) is installed — converting to the BGR numpy
    # array OpenCV expects everywhere else in this pipeline.
    image = cv2.imread(path, cv2.IMREAD_COLOR)
    if image is not None:
        return image

    try:
        from PIL import Image
        pil_image = Image.open(path).convert("RGB")
        image = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)
        return image
    except Exception as exc:
        raise ValueError(
            f"Could not read image at {path}. Unsupported or corrupt file. "
            f"If this is an AVIF/HEIC file, ensure the matching Pillow plugin "
            f"(e.g. `pip install pillow-avif-plugin`) is installed. ({exc})"
        ) from exc


def resize_for_processing(image: np.ndarray, max_dim: int = 2000) -> np.ndarray:
    """Cap resolution for consistent, fast downstream processing without
    destroying the OCR-relevant detail typical phone photos have plenty of."""
    h, w = image.shape[:2]
    scale = min(1.0, max_dim / max(h, w))
    if scale < 1.0:
        image = cv2.resize(image, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    return image


def denoise(image: np.ndarray) -> np.ndarray:
    return cv2.fastNlMeansDenoisingColored(image, None, h=7, hColor=7, templateWindowSize=7, searchWindowSize=21)


def enhance_contrast(image: np.ndarray) -> np.ndarray:
    """CLAHE on the L-channel in LAB space — improves label text contrast
    under uneven lighting without blowing out highlights like a naive
    global histogram equalization would."""
    lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    l = clahe.apply(l)
    merged = cv2.merge((l, a, b))
    return cv2.cvtColor(merged, cv2.COLOR_LAB2BGR)


def sharpen(image: np.ndarray) -> np.ndarray:
    kernel = np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]])
    return cv2.filter2D(image, -1, kernel)


def estimate_skew_angle(image: np.ndarray) -> float:
    """Estimate document rotation via the minAreaRect of thresholded
    foreground pixels. Returns degrees; 0 if no clear skew is detected."""
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = cv2.bitwise_not(gray)
    thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
    coords = np.column_stack(np.where(thresh > 0))
    if coords.shape[0] < 20:
        return 0.0
    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle
    # Ignore near-zero noise and implausibly large angles (likely a bad estimate,
    # not a real skew) rather than "correcting" a well-aligned or unusual image.
    if abs(angle) < 0.5 or abs(angle) > 20:
        return 0.0
    return float(angle)


def deskew(image: np.ndarray, angle_deg: float) -> np.ndarray:
    h, w = image.shape[:2]
    center = (w // 2, h // 2)
    matrix = cv2.getRotationMatrix2D(center, angle_deg, 1.0)
    return cv2.warpAffine(
        image, matrix, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )


def preprocess(path: str) -> PreprocessResult:
    """
    Full pipeline: resize → denoise → contrast enhance → sharpen → deskew.
    Order matters — deskew runs last so the angle estimate is computed
    on the cleaned-up image, not raw noisy pixels.
    """
    image = load_image(path)
    image = resize_for_processing(image)
    image = denoise(image)
    image = enhance_contrast(image)
    image = sharpen(image)

    angle = estimate_skew_angle(image)
    was_deskewed = angle != 0.0
    if was_deskewed:
        image = deskew(image, angle)

    h, w = image.shape[:2]
    return PreprocessResult(image=image, width_px=w, height_px=h, was_deskewed=was_deskewed, skew_angle_deg=angle)


def save_image(image: np.ndarray, out_path: str) -> None:
    ok = cv2.imwrite(out_path, image)
    if not ok:
        raise IOError(f"Failed to write processed image to {out_path}")
