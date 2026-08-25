import base64
from unittest.mock import MagicMock

import pytest
from PIL import Image

from src.ocr.ocr import (
    BoundingBox,
    PageTranscription,
    TranscribedRegion,
    _load_image,
    resolve_clarification,
    transcribe_page,
)


@pytest.fixture()
def sample_png(tmp_path):
    path = tmp_path / "page.png"
    Image.new("RGB", (4, 4), color="white").save(path)
    return path


def test_load_image_encodes_base64(sample_png):
    data, media_type = _load_image(sample_png)
    assert media_type == "image/png"
    assert base64.standard_b64decode(data) == sample_png.read_bytes()


def test_load_image_rejects_unsupported_extension(tmp_path):
    path = tmp_path / "page.pdf"
    path.write_bytes(b"not an image")
    with pytest.raises(ValueError, match="Unsupported image type"):
        _load_image(path)


def _fake_region(needs_clarification=False):
    return TranscribedRegion(
        question="1",
        part="(a)",
        lines=["0.7^6 x 0.3 = 0.0353"],
        bounding_box=BoundingBox(x=0.1, y=0.1, width=0.5, height=0.1),
        needs_clarification=needs_clarification,
        clarification_question="Is this a 4 or a 9?" if needs_clarification else None,
    )


def test_transcribe_page_sends_image_and_returns_parsed_output(sample_png):
    fake_transcription = PageTranscription(page_number=99, regions=[_fake_region()])
    fake_response = MagicMock()
    fake_response.parsed_output = fake_transcription

    fake_client = MagicMock()
    fake_client.messages.parse.return_value = fake_response

    result = transcribe_page(sample_png, page_number=3, client=fake_client)

    assert result.page_number == 3  # overwritten with the requested page number
    assert result.regions[0].question == "1"

    call_kwargs = fake_client.messages.parse.call_args.kwargs
    assert call_kwargs["output_format"] is PageTranscription
    content = call_kwargs["messages"][0]["content"]
    image_block = next(c for c in content if c["type"] == "image")
    assert image_block["source"]["media_type"] == "image/png"


def test_resolve_clarification_finalizes_region():
    transcription = PageTranscription(page_number=1, regions=[_fake_region(needs_clarification=True)])

    resolve_clarification(transcription, 0, "It's a 9")

    region = transcription.regions[0]
    assert region.needs_clarification is False
    assert region.clarification_question is None
    assert region.lines[-1] == "[clarified] It's a 9"


def test_resolve_clarification_rejects_region_without_pending_clarification():
    transcription = PageTranscription(page_number=1, regions=[_fake_region(needs_clarification=False)])

    with pytest.raises(ValueError, match="no pending clarification"):
        resolve_clarification(transcription, 0, "It's a 9")
