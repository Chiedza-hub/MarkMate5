from io import BytesIO

import pytest
from PIL import Image

from src.ocr.preprocess import deskew_page_image, split_pdf_to_page_images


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


def _make_tilted_page_photo(path, page_size=(300, 400), angle=12):
    """Simulates a phone photo of a tilted page: a white rectangle rotated
    against a dark background, the same shape distortion a real photographed
    page has when the camera isn't held square to it.
    """
    page = Image.new("RGBA", page_size, (255, 255, 255, 255))
    rotated = page.rotate(angle, expand=True, fillcolor=(0, 0, 0, 0))
    canvas = Image.new("RGB", (page_size[0] + 400, page_size[1] + 400), (20, 20, 20))
    offset = ((canvas.width - rotated.width) // 2, (canvas.height - rotated.height) // 2)
    canvas.paste(rotated, offset, rotated)
    canvas.save(path)


def test_deskew_page_image_straightens_a_tilted_page(tmp_path):
    path = tmp_path / "tilted.png"
    _make_tilted_page_photo(path, page_size=(300, 400), angle=12)

    result = deskew_page_image(path)

    assert result != path.read_bytes(), "a confidently-detected tilted page should be transformed"
    deskewed = Image.open(BytesIO(result))
    # warpPerspective's destination rectangle is built from the detected
    # corners' pixel distances, so a few pixels of slack versus the exact
    # pre-rotation size is expected -- this checks it's back to "a portrait
    # rectangle close to the original size", not an exact pixel match.
    assert abs(deskewed.width - 300) <= 5
    assert abs(deskewed.height - 400) <= 5


def test_deskew_page_image_falls_back_when_no_page_boundary_found(tmp_path):
    path = tmp_path / "blank.png"
    Image.new("RGB", (400, 400), "white").save(path)

    result = deskew_page_image(path)

    assert result == path.read_bytes()


def test_deskew_page_image_falls_back_on_borderless_full_frame_page(tmp_path):
    # A page image with no surrounding background at all (e.g. a rendered
    # PDF page, or a photo cropped tight to the paper already) -- there's no
    # boundary contour to find, so this must pass through unchanged rather
    # than mangling an already-fine image.
    path = tmp_path / "full_frame.png"
    Image.new("RGB", (600, 800), "white").save(path)

    result = deskew_page_image(path)

    assert result == path.read_bytes()


def test_deskew_page_image_falls_back_on_unreadable_file(tmp_path):
    path = tmp_path / "not_an_image.png"
    path.write_bytes(b"not really a png")

    result = deskew_page_image(path)

    assert result == path.read_bytes()
