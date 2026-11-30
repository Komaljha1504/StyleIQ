"""Test factories for domain objects and synthetic garment images (self-created, no licensing concerns)."""

from __future__ import annotations

import io

from PIL import Image, ImageDraw

from app.domain.colors import named_color_lab
from app.recommendations.types import Garment, GarmentColor


def garment(gid: str, subcategory: str, color: str = "black", pattern: str = "solid", **kwargs: object) -> Garment:
    second = kwargs.pop("second_color", None)
    colors = [GarmentColor(color, named_color_lab(color), 0.8 if second else 1.0)]
    if second:
        colors.append(GarmentColor(str(second), named_color_lab(str(second)), 0.2))
    return Garment(id=gid, name=f"{color} {subcategory}", subcategory=subcategory, colors=colors, pattern=pattern,
                   **kwargs)  # type: ignore[arg-type]


def basic_wardrobe() -> list[Garment]:
    """A small, realistic unisex college/office wardrobe."""
    return [
        garment("t1", "tshirt", "white", styles=["casual", "minimalist"]),
        garment("t2", "tshirt", "navy", styles=["casual"]),
        garment("t3", "shirt_formal", "sky blue", styles=["formal", "classic"]),
        garment("t4", "shirt_casual", "olive", styles=["casual", "smart_casual"]),
        garment("b1", "jeans", "denim blue", styles=["casual", "streetwear"]),
        garment("b2", "chinos", "beige", styles=["smart_casual", "classic"]),
        garment("b3", "trousers_formal", "charcoal", styles=["formal", "classic"]),
        garment("f1", "sneakers", "white", styles=["casual", "minimalist"]),
        garment("f2", "formal_shoes", "black", styles=["formal"]),
    ]


def shirt_image(rgb: tuple[int, int, int] = (200, 30, 40), background: tuple[int, int, int] = (235, 235, 235),
                stripes: tuple[int, int, int] | None = None, size: int = 400, fmt: str = "PNG") -> bytes:
    img = Image.new("RGB", (size, size), background)
    d = ImageDraw.Draw(img)
    s = size / 400
    poly = [(120, 80), (280, 80), (330, 140), (300, 160), (280, 140), (280, 340), (120, 340), (120, 140), (100, 160),
            (70, 140)]
    d.polygon([(x * s, y * s) for x, y in poly], fill=rgb)
    if stripes:
        for y in range(int(90 * s), int(340 * s), int(22 * s)):
            d.rectangle([int(120 * s), y, int(280 * s), y + int(8 * s)], fill=stripes)
    buf = io.BytesIO()
    img.save(buf, format=fmt)
    return buf.getvalue()


def trousers_image(rgb: tuple[int, int, int] = (40, 50, 80), size: int = 400) -> bytes:
    img = Image.new("RGB", (size, size), (240, 240, 238))
    d = ImageDraw.Draw(img)
    d.polygon([(140, 50), (260, 50), (275, 360), (215, 360), (200, 150), (185, 360), (125, 360)], fill=rgb)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
