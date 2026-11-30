"""Secure image decoding, normalisation and perceptual hashing.

Uploaded bytes are untrusted. We verify the real format from the file content (not the
filename or client-declared MIME type), cap dimensions to defeat decompression bombs, apply
EXIF orientation, then RE-ENCODE the image. Re-encoding drops all metadata (including GPS
location embedded by phone cameras) and neutralises polyglot files.
"""

from __future__ import annotations

import io
from dataclasses import dataclass

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import get_settings
from app.core.errors import ValidationAppError

ALLOWED_FORMATS = {"JPEG": "image/jpeg", "PNG": "image/png", "WEBP": "image/webp"}
MAX_STORED_SIDE = 1600
THUMB_SIDE = 480


@dataclass(frozen=True)
class ProcessedImage:
    image: Image.Image  # RGB, orientation-corrected, resized
    data: bytes  # re-encoded JPEG bytes (metadata stripped)
    thumbnail: bytes
    content_type: str
    width: int
    height: int
    source_format: str
    phash: int
    mean_lab: tuple[float, float, float]  # average colour of the central region (duplicate check)


def decode_upload(raw: bytes) -> ProcessedImage:
    settings = get_settings()
    if not raw:
        raise ValidationAppError("The uploaded file is empty", code="empty_file")
    if len(raw) > settings.max_upload_bytes:
        raise ValidationAppError(
            f"Image exceeds the {settings.max_upload_bytes // (1024 * 1024)} MB limit", code="file_too_large")
    Image.MAX_IMAGE_PIXELS = settings.max_image_pixels
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            fmt = (probe.format or "").upper()
            if fmt not in ALLOWED_FORMATS:
                raise ValidationAppError("Unsupported image format. Use JPEG, PNG or WebP.",
                                         code="unsupported_format", details={"detected": fmt or "unknown"})
            probe.verify()  # structural integrity check
        image = Image.open(io.BytesIO(raw))
        image.load()
    except Image.DecompressionBombError as exc:
        raise ValidationAppError("Image dimensions are too large", code="image_too_large") from exc
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise ValidationAppError("The file is not a valid image", code="invalid_image") from exc

    image = ImageOps.exif_transpose(image)
    image = _to_rgb(image)
    if min(image.size) < 64:
        raise ValidationAppError("Image is too small (minimum 64 px on each side)", code="image_too_small")
    image.thumbnail((MAX_STORED_SIDE, MAX_STORED_SIDE), Image.Resampling.LANCZOS)
    data = _encode_jpeg(image, quality=90)
    thumb = image.copy()
    thumb.thumbnail((THUMB_SIDE, THUMB_SIDE), Image.Resampling.LANCZOS)
    return ProcessedImage(image=image, data=data, thumbnail=_encode_jpeg(thumb, quality=82),
                          content_type="image/jpeg", width=image.width, height=image.height,
                          source_format=fmt, phash=perceptual_hash(image), mean_lab=central_mean_lab(image))


def _to_rgb(image: Image.Image) -> Image.Image:
    if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
        rgba = image.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.split()[-1])
        return background
    return image.convert("RGB")


def _encode_jpeg(image: Image.Image, quality: int) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=quality, optimize=True)  # no exif= -> metadata dropped
    return buffer.getvalue()


def perceptual_hash(image: Image.Image) -> int:
    """64-bit DCT perceptual hash (pHash). Near-identical photos have small Hamming distance."""
    gray = cv2.cvtColor(np.asarray(image.convert("RGB")), cv2.COLOR_RGB2GRAY)
    small = cv2.resize(gray, (32, 32), interpolation=cv2.INTER_AREA).astype(np.float32)
    dct = cv2.dct(small)[:8, :8]
    median = np.median(dct.flatten()[1:])
    bits = (dct > median).flatten()
    value = 0
    for bit in bits:
        value = (value << 1) | int(bit)
    # Store as signed 64-bit for PostgreSQL BIGINT.
    return value - (1 << 64) if value >= (1 << 63) else value


def central_mean_lab(image: Image.Image) -> tuple[float, float, float]:
    from app.domain.colors import srgb_to_lab

    w, h = image.size
    crop = image.crop((int(w * 0.2), int(h * 0.2), int(w * 0.8), int(h * 0.8))).resize((32, 32))
    lab = srgb_to_lab(np.asarray(crop, dtype=np.float64).reshape(-1, 3)).mean(axis=0)
    return float(lab[0]), float(lab[1]), float(lab[2])


def is_duplicate(phash_a: int, lab_a: tuple[float, float, float] | list[float] | None, phash_b: int,
                 lab_b: tuple[float, float, float] | list[float] | None) -> bool:
    """Same structure (pHash) AND same colour. pHash alone works on greyscale, so two different-coloured
    garments photographed the same way would otherwise be flagged as duplicates."""
    if hamming_distance(phash_a, phash_b) > 2:
        return False
    if lab_a is None or lab_b is None:
        return True
    return float(np.linalg.norm(np.asarray(lab_a) - np.asarray(lab_b))) < 6.0


def hamming_distance(a: int, b: int) -> int:
    return bin((a ^ b) & ((1 << 64) - 1)).count("1")
