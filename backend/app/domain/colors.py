"""Colour science utilities: sRGB <-> CIELAB, CIEDE2000 and a named fashion palette.

Colour names matter to users ("navy", "mustard", "maroon"), while LAB values matter to
algorithms. We store both: every extracted colour is snapped to the nearest named colour
by CIEDE2000 distance, and the raw LAB value is retained for harmony scoring.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

# Named palette tuned for clothing (includes colours common in Indian fashion).
PALETTE_HEX: dict[str, str] = {
    "black": "#1a1a1a", "charcoal": "#36454f", "grey": "#8d8d8d", "light grey": "#c8c8c8", "white": "#f5f5f5",
    "off-white": "#ece6d8", "cream": "#f1e3c6", "beige": "#d8c3a5", "khaki": "#b7a57a", "camel": "#b8865b",
    "tan": "#c19a6b", "brown": "#6f4e37", "chocolate": "#4a2c1f", "navy": "#1f2a44", "denim blue": "#3b5b84",
    "blue": "#2f5fb3", "sky blue": "#8ec5e8", "teal": "#1f7a7a", "turquoise": "#36b5b0", "olive": "#6b6b2f",
    "green": "#2f8f4e", "mint": "#a8e0c0", "bottle green": "#1e4d36", "yellow": "#f2d13d",
    "mustard": "#c9a227", "orange": "#e07b2f", "rust": "#a8461f", "coral": "#f07f6b", "red": "#c62f2f",
    "maroon": "#6d1f2c", "burgundy": "#7a1f3d", "pink": "#f2a6bf", "hot pink": "#e0457b", "magenta": "#b5267a",
    "lavender": "#b9a6d9", "purple": "#6b3fa0", "wine": "#5a1a2e", "gold": "#c5a253", "silver": "#b8bcc2",
    "peach": "#f6c2a0",
}

# Colours that behave as neutrals in outfit coordination even if they have some chroma.
FASHION_NEUTRALS = frozenset({
    "black", "charcoal", "grey", "light grey", "white", "off-white", "cream", "beige", "khaki", "camel", "tan",
    "brown", "chocolate", "navy", "denim blue", "olive", "silver",
})


@dataclass(frozen=True)
class Lab:
    l: float  # noqa: E741 - CIELAB lightness; the conventional name
    a: float
    b: float

    @property
    def chroma(self) -> float:
        return math.hypot(self.a, self.b)

    @property
    def hue(self) -> float:
        """Hue angle in degrees [0, 360)."""
        return math.degrees(math.atan2(self.b, self.a)) % 360.0


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def rgb_to_hex(rgb: tuple[int, int, int] | np.ndarray) -> str:
    r, g, b = (int(max(0, min(255, round(float(c))))) for c in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def srgb_to_lab(rgb: np.ndarray) -> np.ndarray:
    """Convert an (N, 3) array of sRGB values in 0..255 to CIELAB (D65)."""
    arr = np.asarray(rgb, dtype=np.float64) / 255.0
    linear = np.where(arr <= 0.04045, arr / 12.92, ((arr + 0.055) / 1.055) ** 2.4)
    m = np.array([[0.4124564, 0.3575761, 0.1804375],
                  [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = linear @ m.T
    xyz /= np.array([0.95047, 1.0, 1.08883])
    eps = 216 / 24389
    kappa = 24389 / 27
    f = np.where(xyz > eps, np.cbrt(xyz), (kappa * xyz + 16) / 116)
    l_ = 116 * f[:, 1] - 16
    a_ = 500 * (f[:, 0] - f[:, 1])
    b_ = 200 * (f[:, 1] - f[:, 2])
    return np.stack([l_, a_, b_], axis=1)


def lab_to_srgb(lab: np.ndarray) -> np.ndarray:
    lab = np.atleast_2d(np.asarray(lab, dtype=np.float64))
    fy = (lab[:, 0] + 16) / 116
    fx = fy + lab[:, 1] / 500
    fz = fy - lab[:, 2] / 200
    eps = 216 / 24389
    kappa = 24389 / 27
    x = np.where(fx ** 3 > eps, fx ** 3, (116 * fx - 16) / kappa)
    y = np.where(lab[:, 0] > kappa * eps, fy ** 3, lab[:, 0] / kappa)
    z = np.where(fz ** 3 > eps, fz ** 3, (116 * fz - 16) / kappa)
    xyz = np.stack([x, y, z], axis=1) * np.array([0.95047, 1.0, 1.08883])
    m_inv = np.array([[3.2404542, -1.5371385, -0.4985314],
                      [-0.9692660, 1.8760108, 0.0415560],
                      [0.0556434, -0.2040259, 1.0572252]])
    linear = np.clip(xyz @ m_inv.T, 0, 1)
    srgb = np.where(linear <= 0.0031308, 12.92 * linear, 1.055 * linear ** (1 / 2.4) - 0.055)
    return np.clip(srgb * 255, 0, 255)


def delta_e2000(lab1: np.ndarray, lab2: np.ndarray) -> np.ndarray:
    """Vectorised CIEDE2000 colour difference between broadcastable LAB arrays."""
    lab1 = np.asarray(lab1, dtype=np.float64)
    lab2 = np.asarray(lab2, dtype=np.float64)
    l1, a1, b1 = lab1[..., 0], lab1[..., 1], lab1[..., 2]
    l2, a2, b2 = lab2[..., 0], lab2[..., 1], lab2[..., 2]
    c1 = np.hypot(a1, b1)
    c2 = np.hypot(a2, b2)
    c_bar = (c1 + c2) / 2
    g = 0.5 * (1 - np.sqrt(c_bar ** 7 / (c_bar ** 7 + 25 ** 7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.degrees(np.arctan2(b1, a1p)) % 360
    h2p = np.degrees(np.arctan2(b2, a2p)) % 360
    dlp = l2 - l1
    dcp = c2p - c1p
    dhp = h2p - h1p
    dhp = np.where(c1p * c2p == 0, 0, np.where(dhp > 180, dhp - 360, np.where(dhp < -180, dhp + 360, dhp)))
    dhp_big = 2 * np.sqrt(c1p * c2p) * np.sin(np.radians(dhp / 2))
    l_bar = (l1 + l2) / 2
    cp_bar = (c1p + c2p) / 2
    hsum = h1p + h2p
    hp_bar = np.where(c1p * c2p == 0, hsum,
                      np.where(np.abs(h1p - h2p) <= 180, hsum / 2,
                               np.where(hsum < 360, (hsum + 360) / 2, (hsum - 360) / 2)))
    t = (1 - 0.17 * np.cos(np.radians(hp_bar - 30)) + 0.24 * np.cos(np.radians(2 * hp_bar))
         + 0.32 * np.cos(np.radians(3 * hp_bar + 6)) - 0.20 * np.cos(np.radians(4 * hp_bar - 63)))
    d_theta = 30 * np.exp(-(((hp_bar - 275) / 25) ** 2))
    rc = 2 * np.sqrt(cp_bar ** 7 / (cp_bar ** 7 + 25 ** 7))
    sl = 1 + (0.015 * (l_bar - 50) ** 2) / np.sqrt(20 + (l_bar - 50) ** 2)
    sc = 1 + 0.045 * cp_bar
    sh = 1 + 0.015 * cp_bar * t
    rt = -np.sin(np.radians(2 * d_theta)) * rc
    return np.sqrt((dlp / sl) ** 2 + (dcp / sc) ** 2 + (dhp_big / sh) ** 2 + rt * (dcp / sc) * (dhp_big / sh))


@lru_cache(maxsize=1)
def _palette_lab() -> tuple[list[str], np.ndarray]:
    names = list(PALETTE_HEX)
    rgb = np.array([hex_to_rgb(PALETTE_HEX[n]) for n in names], dtype=np.float64)
    return names, srgb_to_lab(rgb)


def nearest_color_name(lab: np.ndarray | Lab) -> tuple[str, float]:
    """Snap a LAB colour to the nearest named palette colour; returns (name, deltaE)."""
    vec = np.array([lab.l, lab.a, lab.b]) if isinstance(lab, Lab) else np.asarray(lab, dtype=np.float64)
    names, pal = _palette_lab()
    distances = delta_e2000(pal, vec[None, :])
    idx = int(np.argmin(distances))
    return names[idx], float(distances[idx])


def named_color_lab(name: str) -> Lab:
    names, pal = _palette_lab()
    if name not in PALETTE_HEX:
        raise KeyError(f"Unknown colour name: {name}")
    vec = pal[names.index(name)]
    return Lab(float(vec[0]), float(vec[1]), float(vec[2]))


def is_neutral(name: str | None, lab: Lab | None = None) -> bool:
    if name in FASHION_NEUTRALS:
        return True
    return lab is not None and lab.chroma < 12


def hue_distance(h1: float, h2: float) -> float:
    d = abs(h1 - h2) % 360
    return 360 - d if d > 180 else d
