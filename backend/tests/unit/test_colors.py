import numpy as np
import pytest

from app.domain.colors import (
    PALETTE_HEX,
    delta_e2000,
    hex_to_rgb,
    is_neutral,
    named_color_lab,
    nearest_color_name,
    srgb_to_lab,
)
from app.recommendations.color_harmony import color_harmony
from tests.factories import garment

pytestmark = pytest.mark.no_db


def test_lab_conversion_matches_reference_values() -> None:
    lab = srgb_to_lab(np.array([[255, 255, 255], [0, 0, 0], [255, 0, 0]]))
    assert lab[0] == pytest.approx([100, 0, 0], abs=0.05)
    assert lab[1] == pytest.approx([0, 0, 0], abs=0.05)
    assert lab[2] == pytest.approx([53.24, 80.09, 67.20], abs=0.1)  # standard sRGB red in CIELAB


def test_ciede2000_reference_pairs() -> None:
    # Reference pairs from Sharma, Wu & Dalal (2005) CIEDE2000 test data.
    a = np.array([[50.0, 2.6772, -79.7751], [50.0, 2.5, 0.0]])
    b = np.array([[50.0, 0.0, -82.7485], [73.0, 25.0, -18.0]])
    assert delta_e2000(a, b) == pytest.approx([2.0425, 27.1492], abs=1e-3)


@pytest.mark.parametrize("name", ["navy", "maroon", "mustard", "white", "olive"])
def test_palette_colours_snap_to_themselves(name: str) -> None:
    lab = srgb_to_lab(np.array([hex_to_rgb(PALETTE_HEX[name])]))[0]
    snapped, distance = nearest_color_name(lab)
    assert snapped == name and distance < 1e-6


def test_neutrality() -> None:
    assert is_neutral("navy") and is_neutral("beige")
    assert not is_neutral("hot pink", named_color_lab("hot pink"))


def test_harmony_prefers_neutral_accent_over_clash() -> None:
    calm, _ = color_harmony([garment("a", "tshirt", "mustard"), garment("b", "jeans", "denim blue")])
    # Saturated hues roughly 90 degrees apart (orange vs magenta) are the rule's definition of a clash.
    clash, reasons = color_harmony([garment("a", "tshirt", "orange"), garment("b", "skirt", "magenta")])
    assert calm > clash
    assert any("clash" in r for r in reasons)


def test_harmony_rewards_light_dark_contrast() -> None:
    contrast, _ = color_harmony([garment("a", "shirt_formal", "white"), garment("b", "trousers_formal", "black")])
    flat, _ = color_harmony([garment("a", "shirt_formal", "red"), garment("b", "trousers_formal", "red")])
    assert contrast > flat
