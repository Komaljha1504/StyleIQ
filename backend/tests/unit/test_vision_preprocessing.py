"""Image validation and classical CV (no model weights needed)."""

import io

import numpy as np
import pytest
from PIL import Image

from app.computer_vision.color import extract_colors
from app.computer_vision.pipeline import FallbackGarmentAnalyzer
from app.computer_vision.preprocessing import decode_upload, hamming_distance, is_duplicate, perceptual_hash
from app.computer_vision.segmentation import segment_garment
from app.core.errors import ValidationAppError
from tests.factories import shirt_image

pytestmark = pytest.mark.no_db


def _img(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data)).convert("RGB")


@pytest.mark.parametrize("fmt", ["PNG", "JPEG", "WEBP"])
def test_supported_formats_are_reencoded_as_jpeg(fmt: str) -> None:
    out = decode_upload(shirt_image(fmt=fmt))
    assert out.content_type == "image/jpeg" and out.source_format == ("JPEG" if fmt == "JPEG" else fmt)
    assert out.data[:3] == b"\xff\xd8\xff" and out.width == 400


def test_exif_metadata_including_gps_is_stripped() -> None:
    img = Image.new("RGB", (300, 300), (10, 120, 200))
    exif = Image.Exif()
    exif[0x8825] = {2: (28.0, 36.0, 0.0)}  # GPSInfo IFD
    exif[0x010F] = "PhoneMaker"
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    assert b"PhoneMaker" in buf.getvalue()
    cleaned = decode_upload(buf.getvalue())
    assert b"PhoneMaker" not in cleaned.data and not Image.open(io.BytesIO(cleaned.data)).getexif()


@pytest.mark.parametrize("payload,code", [
    (b"", "empty_file"), (b"not an image at all", "invalid_image"), (b"GIF89a" + b"\x00" * 100, "invalid_image"),
])
def test_invalid_uploads_rejected(payload: bytes, code: str) -> None:
    with pytest.raises(ValidationAppError) as exc:
        decode_upload(payload)
    assert exc.value.code == code


def test_disallowed_but_valid_format_rejected() -> None:
    buf = io.BytesIO()
    Image.new("RGB", (100, 100)).save(buf, format="GIF")
    with pytest.raises(ValidationAppError) as exc:
        decode_upload(buf.getvalue())
    assert exc.value.code == "unsupported_format"


def test_oversized_and_tiny_images_rejected() -> None:
    with pytest.raises(ValidationAppError) as exc:
        decode_upload(b"\xff" * (10 * 1024 * 1024 + 1))
    assert exc.value.code == "file_too_large"
    buf = io.BytesIO()
    Image.new("RGB", (20, 20)).save(buf, format="PNG")
    with pytest.raises(ValidationAppError):
        decode_upload(buf.getvalue())


def test_perceptual_hash_is_stable_for_near_duplicates() -> None:
    a = _img(shirt_image((200, 30, 40)))
    b = a.resize((390, 390))
    c = _img(shirt_image((30, 60, 200), stripes=(250, 250, 250)))
    assert hamming_distance(perceptual_hash(a), perceptual_hash(b)) <= 4
    assert hamming_distance(perceptual_hash(a), perceptual_hash(c)) > 4


def test_segmentation_isolates_garment_and_colour_ignores_background() -> None:
    seg = segment_garment(_img(shirt_image((200, 30, 40), background=(235, 235, 235))))
    assert seg.method == "border_model" and 0.2 < seg.foreground_ratio < 0.8
    colors = extract_colors(seg.rgb, seg.mask)
    assert colors[0].name == "red" and colors[0].ratio > 0.8
    assert all(c.name not in ("light grey", "white") or c.ratio < 0.15 for c in colors)


def test_two_colour_garment_detects_both_colours() -> None:
    seg = segment_garment(_img(shirt_image((25, 40, 70), stripes=(245, 245, 245))))
    names = {c.name for c in extract_colors(seg.rgb, seg.mask)}
    assert "navy" in names and names & {"white", "off-white", "light grey"}


def test_fallback_analyzer_produces_real_pixel_attributes_without_model() -> None:
    result = FallbackGarmentAnalyzer().analyze(_img(shirt_image((200, 30, 40))))
    assert result.source == "fallback" and result.subcategory is None and result.embedding is None
    assert result.colors[0].name == "red" and result.pattern.value == "solid"
    striped = FallbackGarmentAnalyzer().analyze(_img(shirt_image((25, 40, 70), stripes=(245, 245, 245))))
    assert striped.pattern.value != "solid"


def test_colour_extraction_handles_uniform_image() -> None:
    rgb = np.full((50, 50, 3), 120, np.uint8)
    colors = extract_colors(rgb, np.ones((50, 50), bool))
    assert len(colors) == 1 and colors[0].name == "grey"


def test_duplicate_check_requires_same_structure_and_colour() -> None:
    red = decode_upload(shirt_image((200, 30, 40)))
    red_again = decode_upload(shirt_image((200, 30, 40)))
    blue = decode_upload(shirt_image((30, 60, 200)))
    assert is_duplicate(red.phash, red.mean_lab, red_again.phash, red_again.mean_lab)
    # Same silhouette and framing but a different colour is a different garment, not a duplicate.
    assert not is_duplicate(red.phash, red.mean_lab, blue.phash, blue.mean_lab)
