# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow", "numpy", "matplotlib"]
# ///
"""Draws the two stress fields the public page shows (ADR-0228 amendment 1), from the textbook solution for a plate with a
round hole pulled one way (Kirsch): the von Mises stress around the hole, as a share of the far stress.

    uv run scripts/site-fields.py

writes, to public/assets/site/:

  field-lines.webp     the field as fine white contour lines on a clear ground, for the dark card under "Our own software"
  repair-analysis.webp the field in the contour colours of the contact card, clear where the stress is the far stress, laid
                       over the last photograph of the repair (components/site/repair-sequence.tsx)

Both are pictures of a real solution, and neither is an analysis of any part: the page says "illustrative" where the
coloured one is shown. The hole stands for the cutout's deepest step; where it sits in each picture is set below. The
coloured field is shown only inside the repair's outer rim, so none of it falls on the panel's edge or the backdrop.
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "public" / "assets" / "site"


def von_mises(x: np.ndarray, y: np.ndarray, a: float = 1.0) -> np.ndarray:
    """Kirsch: far stress 1 along x, hole of radius a at the origin. Inside the hole the value is not a number."""
    r = np.hypot(x, y)
    t = np.arctan2(y, x)
    q = (a / np.maximum(r, 1e-9)) ** 2
    srr = 0.5 * (1 - q) + 0.5 * (1 - 4 * q + 3 * q * q) * np.cos(2 * t)
    stt = 0.5 * (1 + q) - 0.5 * (1 + 3 * q * q) * np.cos(2 * t)
    srt = -0.5 * (1 + 2 * q - 3 * q * q) * np.sin(2 * t)
    field = np.sqrt(srr * srr - srr * stt + stt * stt + 3 * srt * srt)
    field[r < a] = np.nan
    return field


def grid(width: int, height: int, centre: tuple[float, float], radius: float, turn: float = 0.0):
    """The picture's points in the hole's own measure: `centre` and `radius` are shares of the picture's width."""
    px, py = np.meshgrid(np.arange(width), np.arange(height))
    x = (px - centre[0] * width) / (radius * width)
    y = (py - centre[1] * width) / (radius * width)
    c, s = np.cos(turn), np.sin(turn)
    return x * c + y * s, -x * s + y * c


def lines() -> None:
    width, height = 1400, 1100
    x, y = grid(width, height, (0.66, 0.26), 0.085, turn=np.radians(-18))
    field = von_mises(x, y)
    figure = plt.figure(figsize=(width / 100, height / 100), dpi=100)
    axes = figure.add_axes((0, 0, 1, 1))
    axes.set_axis_off()
    levels = np.concatenate([np.linspace(0.1, 0.96, 12), np.linspace(1.04, 2.9, 22)])
    axes.contour(field, levels=levels, colors="white", linewidths=0.9, alpha=0.5)
    axes.contour(np.hypot(x, y), levels=[1.0], colors="white", linewidths=1.6, alpha=0.95)
    axes.set_xlim(0, width)
    axes.set_ylim(height, 0)
    figure.savefig(OUT / "field-lines.png", transparent=True)
    plt.close(figure)
    Image.open(OUT / "field-lines.png").save(OUT / "field-lines.webp", "WEBP", quality=90, method=6)
    (OUT / "field-lines.png").unlink()


# The contact card's scale, from the far stress up: blue, cyan, green, yellow, orange, red.
SCALE = LinearSegmentedColormap.from_list("contour", ["#1418f0", "#12c4f0", "#3fdc5a", "#ffd91a", "#ff8a1a", "#ff2a12"])


def analysis(centre: tuple[float, float], radius: float, rim: float, size: tuple[int, int] = (2200, 1228)) -> None:
    """`centre`, `radius` (the hole's) and `rim` (the repair's outer edge) are shares of the picture's width; `size` is
    the photograph's (public/assets/site/step-top.webp)."""
    width, height = size
    x, y = grid(width, height, centre, radius)
    field = von_mises(x, y)
    # In bands, as a contour plot is: twelve steps from the far stress to the peak (three times it).
    steps = 12
    share = np.clip((field - 1.0) / 2.0, 0, 1)
    band = np.floor(share * steps) / (steps - 1)
    colour = SCALE(np.clip(band, 0, 1))
    # Clear where the stress is the far stress or less, and inside the repair; full only near the peak.
    alpha = np.clip((field - 1.02) / 0.5, 0, 1) ** 0.8
    alpha[np.isnan(field)] = 0
    # Nothing past the repair's rim: the field fades out over the last tenth of the way to it.
    away = np.hypot(x, y) * radius / rim
    alpha *= np.clip((1.0 - away) / 0.1, 0, 1)
    colour[..., 3] = alpha * 0.92
    colour[np.isnan(field)] = 0
    Image.fromarray((colour * 255).astype(np.uint8), "RGBA").save(OUT / "repair-analysis.webp", "WEBP", quality=90, method=6)


if __name__ == "__main__":
    lines()
    # The photograph's repair: its middle at 0.499 of the width and 0.493 of the height (0.275 of the width), its rim
    # 0.452 of the width across, measured on the render; the hole is the two deepest steps.
    analysis(centre=(0.499, 0.275), radius=0.052, rim=0.226)
    for name in ("field-lines.webp", "repair-analysis.webp"):
        print(name, (OUT / name).stat().st_size // 1024, "KB")
