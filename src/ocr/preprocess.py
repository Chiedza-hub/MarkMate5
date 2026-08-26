"""Prepares a page image for the vision-LLM transcription step (src/ocr/ocr.py).

Currently handles converting an uploaded PDF of a student's handwritten
script into one PNG image per page, so the same per-page pipeline built for
camera photos (transcribe -> grade -> annotate) runs unchanged regardless of
whether the student captured pages with their phone's camera or
scanned/exported the whole script as a single PDF.

Server-side edge detection/deskew for camera-photographed pages (PLAN.md's
other planned preprocessing step) is not yet implemented here.
"""

from io import BytesIO
from pathlib import Path

import pdfplumber

_RESOLUTION = 200  # DPI -- legible for handwriting without producing huge files


def split_pdf_to_page_images(pdf_path: str | Path) -> list[bytes]:
    """Rasterizes every page of a PDF into PNG bytes, in page order."""
    images = []
    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            buffer = BytesIO()
            page.to_image(resolution=_RESOLUTION).original.convert("RGB").save(buffer, format="PNG")
            images.append(buffer.getvalue())
    return images
