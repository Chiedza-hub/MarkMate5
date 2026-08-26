from io import BytesIO

import pytest
from PIL import Image

from src.ocr.preprocess import split_pdf_to_page_images


def _make_pdf(path, page_colors):
    images = [Image.new("RGB", (200, 300), color) for color in page_colors]
    buffer = BytesIO()
    images[0].save(buffer, format="PDF", save_all=True, append_images=images[1:])
    path.write_bytes(buffer.getvalue())


@pytest.fixture()
def two_page_pdf(tmp_path):
    path = tmp_path / "script.pdf"
    _make_pdf(path, ["white", "lightgray"])
    return path


def test_split_pdf_to_page_images_returns_one_png_per_page(two_page_pdf):
    images = split_pdf_to_page_images(two_page_pdf)

    assert len(images) == 2
    for image_bytes in images:
        assert image_bytes[:8] == b"\x89PNG\r\n\x1a\n"


def test_split_pdf_to_page_images_preserves_page_order(two_page_pdf):
    images = split_pdf_to_page_images(two_page_pdf)

    first = Image.open(BytesIO(images[0]))
    second = Image.open(BytesIO(images[1]))
    assert first.getpixel((0, 0)) == (255, 255, 255)  # white
    assert second.getpixel((0, 0)) == (211, 211, 211)  # lightgray


def test_split_pdf_to_page_images_single_page(tmp_path):
    path = tmp_path / "single.pdf"
    _make_pdf(path, ["white"])

    images = split_pdf_to_page_images(path)

    assert len(images) == 1
