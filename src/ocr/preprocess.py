"""Prepares a page image for the vision-LLM transcription step (src/ocr/ocr.py).

Two independent preparation steps live here:
- Converting an uploaded PDF of a student's handwritten script into one PNG
  image per page, so the same per-page pipeline (transcribe -> grade ->
  annotate) runs unchanged whether the student captured pages with their
  phone's camera or scanned/exported the whole script as a single PDF.
- Deskewing a photographed page: finding the physical page's boundary in the
  photo and perspective-warping it into a flat rectangle, which corrects
  in-plane rotation and keystone distortion (camera not held directly
  overhead) in a single transform -- the same technique document-scanner
  apps use, rather than a rotation-only fix that leaves keystone distortion
  in place.
"""

from io import BytesIO
from pathlib import Path

import cv2
import numpy as np
import pdfplumber

_RESOLUTION = 200  # DPI -- legible for handwriting without producing huge files

# A candidate contour must cover at least this fraction of the photo's area
# to be trusted as "the page" rather than noise/clutter in the background.
_MIN_PAGE_AREA_RATIO = 0.2


def split_pdf_to_page_images(pdf_path: str | Path) -> list[bytes]:
    """Rasterizes every page of a PDF into PNG bytes, in page order."""
    images = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            buffer = BytesIO()
            page.to_image(resolution=_RESOLUTION).original.convert("RGB").save(buffer, format="PNG")
            images.append(buffer.getvalue())
    return images


def _order_corners(points: np.ndarray) -> np.ndarray:
    """Orders 4 points as top-left, top-right, bottom-right, bottom-left --
    required because contour points come back in arbitrary winding order,
    but a perspective transform needs to know which corner is which.
    """
    ordered = np.zeros((4, 2), dtype="float32")
    total = points.sum(axis=1)
    ordered[0] = points[np.argmin(total)]  # smallest x+y -> top-left
    ordered[2] = points[np.argmax(total)]  # largest x+y -> bottom-right
    diff = np.diff(points, axis=1)
    ordered[1] = points[np.argmin(diff)]  # smallest y-x -> top-right
    ordered[3] = points[np.argmax(diff)]  # largest y-x -> bottom-left
    return ordered


def _find_page_corners(gray: np.ndarray) -> np.ndarray | None:
    """Finds the largest 4-sided contour that plausibly is the page, or None
    if nothing in the photo confidently looks like a page boundary.
    """
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.dilate(cv2.Canny(blurred, 50, 150), None, iterations=1)

    contours, _ = cv2.findContours(edges, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None

    image_area = gray.shape[0] * gray.shape[1]
    for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:5]:
        perimeter = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * perimeter, True)
        if len(approx) == 4 and cv2.contourArea(approx) >= _MIN_PAGE_AREA_RATIO * image_area:
            return approx.reshape(4, 2).astype("float32")
    return None


def deskew_page_image(image_path: str | Path) -> bytes:
    """Finds the page boundary in a photographed page and perspective-warps
    it flat, correcting rotation and keystone distortion together. Falls
    back to returning the original image byte-for-byte whenever a confident
    4-corner boundary can't be found (poor contrast, clutter, a PDF-derived
    page with no visible border, ...) -- skipping the correction beats
    risking a botched crop on a page that was already fine.
    """
    original_bytes = Path(image_path).read_bytes()

    image = cv2.imread(str(image_path))
    if image is None:
        return original_bytes

    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    corners = _find_page_corners(gray)
    if corners is None:
        return original_bytes

    top_left, top_right, bottom_right, bottom_left = _order_corners(corners)

    max_width = int(max(
        np.linalg.norm(bottom_right - bottom_left), np.linalg.norm(top_right - top_left)
    ))
    max_height = int(max(
        np.linalg.norm(top_right - bottom_right), np.linalg.norm(top_left - bottom_left)
    ))
    if max_width == 0 or max_height == 0:
        return original_bytes

    destination = np.array(
        [[0, 0], [max_width - 1, 0], [max_width - 1, max_height - 1], [0, max_height - 1]],
        dtype="float32",
    )
    matrix = cv2.getPerspectiveTransform(
        np.array([top_left, top_right, bottom_right, bottom_left], dtype="float32"), destination
    )
    warped = cv2.warpPerspective(image, matrix, (max_width, max_height))

    success, encoded = cv2.imencode(".png", warped)
    return encoded.tobytes() if success else original_bytes
