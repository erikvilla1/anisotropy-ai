# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow", "numpy", "matplotlib", "scipy"]
# ///
"""Draws the stress fields the public page shows (ADR-0228 amendments 1 and 9).

    uv run scripts/site-fields.py            all three
    uv run scripts/site-fields.py ground     one of them, by name: lines, analysis, ground

writes, to public/assets/site/:

  field-lines.webp     the field as fine white contour lines on a clear ground, for the dark card under "Our own software"
  repair-analysis.webp the field in contour colours, clear where the stress is the far stress, laid over the last
                       photograph of the repair (components/site/walkthrough.tsx)
  field-ground.webp    the field round the logo's own triangle, in the scale's colours and clear where the stress is the
                       far stress: the ground of the screen the first window opens into (components/site/stage.tsx)

The first two are the textbook solution for a plate with a round hole pulled one way (Kirsch): the von Mises stress
round the hole, as a share of the far stress. The hole stands for the cutout's deepest step; where it sits in each picture
is set below. The coloured one is shown only inside the repair's outer rim, so none of it falls on the panel's edge or the
backdrop.

The third is worked out here, on a grid: a plate with a hole the shape of the triangle's outline, sheared out of its plane
(the one loading whose stress is a plain potential's slope, so the whole answer is one solve of Laplace's equation). What
is drawn is the size of that stress as a share of the far stress: it rises round the triangle's two lower corners, and
falls over its top corner and under its base.

All three are pictures of real solutions, and none is an analysis of any part: the page says "illustrative" where the
repair's is shown, and the ground is a decoration.
"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from PIL import Image
from scipy import ndimage, sparse
from scipy.sparse.linalg import spsolve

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


# The ground's colours (app/site.css, `--an-s3` to `--an-s7`, with the ground's own blue under them): at each share of the
# far stress, the colour there, and how much of the ground it covers. Between two of them the colour goes evenly from one
# to the other, so the picture is a gradient and not bands. Where the stress is the far stress the picture is clear, and
# the ground's own blue is seen; under it the ground is taken down toward a darker blue.
GROUND = [
    (0.70, "#050a78", 0.85),
    (0.98, "#050a78", 0.0),
    (1.04, "#3a55ea", 0.0),
    (1.09, "#37cdee", 0.82),
    (1.165, "#3ecf4a", 1.0),
    (1.275, "#d9c62f", 1.0),
    (1.45, "#e07a2c", 1.0),
    (1.76, "#cf3d2c", 1.0),
]
# The triangle's outline in its render (public/assets/site/tribar-photo.webp): its middle, as shares of the render's width
# and height. components/site/stage.tsx and app/site.css place the picture by the same two numbers.
MIDDLE = (0.4997, 0.417)


def shear_round(outline: np.ndarray, size: tuple[int, int], at: tuple[int, int]) -> tuple[np.ndarray, np.ndarray]:
    """The stress round a hole in a plate sheared out of its plane, as a share of the far stress.

    `outline` is the hole, true inside it, laid with its top left corner at `at` in a plate of `size` (across, down) cells.
    The potential is held on the plate's top and bottom rows, one a cell apart far from the hole, and nothing crosses the
    hole's edge or the plate's sides. Returns the stress in every cell, and the hole."""
    nx, ny = size
    hole = np.zeros((ny, nx), bool)
    hole[at[1]:at[1] + outline.shape[0], at[0]:at[0] + outline.shape[1]] = outline
    index = np.full((ny, nx), -1, np.int64)
    index[~hole] = np.arange((~hole).sum())
    count = int((~hole).sum())
    rows, cols, diagonal = [], [], np.zeros(count)
    for one, other in ((index[:, :-1], index[:, 1:]), (index[:-1, :], index[1:, :])):
        joined = (one >= 0) & (other >= 0)
        a, b = one[joined], other[joined]
        rows += [a, b]
        cols += [b, a]
        np.add.at(diagonal, a, 1)
        np.add.at(diagonal, b, 1)
    held, right = 1e6, np.zeros(count)
    top, bottom = index[0][index[0] >= 0], index[-1][index[-1] >= 0]
    diagonal[top] += held
    diagonal[bottom] += held
    right[bottom] = held * (ny - 1)
    rows, cols = np.concatenate(rows), np.concatenate(cols)
    matrix = sparse.csc_matrix(
        (np.concatenate([-np.ones(rows.size), diagonal]), (np.concatenate([rows, np.arange(count)]), np.concatenate([cols, np.arange(count)]))),
        shape=(count, count),
    )
    potential = np.zeros((ny, nx))
    potential[~hole] = spsolve(matrix, right)
    # inside the hole, the nearest value outside it: the slope at the edge is then taken from the plate's side alone
    nearest = ndimage.distance_transform_edt(hole, return_distances=False, return_indices=True)
    potential = potential[nearest[0], nearest[1]]
    down, across = np.gradient(potential)
    return np.hypot(across, down), hole


def ground(cells: int = 150, times: float = 7.0, size: tuple[int, int] = (2800, 1750), inset: float = 0.05) -> None:
    """`cells` is the render's width in the grid's cells, `times` how many renders wide the picture is, and `inset` how far
    inside the triangle's outline the hole's edge lies, as a share of the render's width: the grid's steps along the
    slanted edges, and the sharpest of each corner's peak, are then under the carbon, not beside it."""
    alpha = Image.open(OUT / "tribar-photo.webp").getchannel("A")
    wide, tall = cells, round(cells * alpha.height / alpha.width)
    outline = ndimage.binary_fill_holes(np.asarray(alpha.resize((wide, tall), Image.LANCZOS)) > 128)
    outline = ndimage.binary_erosion(outline, iterations=max(1, round(inset * cells)))
    nx, ny = round(cells * times), round(cells * times * size[1] / size[0])
    at = (round(nx / 2 - MIDDLE[0] * wide), round(ny / 2 - MIDDLE[1] * tall))
    stress, hole = shear_round(outline, (nx, ny), at)
    stress = ndimage.zoom(ndimage.gaussian_filter(stress, 1.6), size[0] / nx, order=3)[: size[1], : size[0]]
    inside = ndimage.zoom(hole.astype(np.float32), size[0] / nx, order=1)[: size[1], : size[0]]
    height, width = stress.shape
    levels = np.array([level for level, _, _ in GROUND])
    colours = np.array([[int(colour[i:i + 2], 16) for i in (1, 3, 5)] for _, colour, _ in GROUND], np.float32)
    cover = np.array([share for _, _, share in GROUND], np.float32)
    picture = np.empty((height, width, 4), np.float32)
    for channel in range(3):
        picture[..., channel] = np.interp(stress, levels, colours[:, channel])
    picture[..., 3] = np.interp(stress, levels, cover) * 255
    # clear inside the hole (the triangle's own opening shows the ground), and toward the picture's edges, so the picture
    # ends in the ground however wide the window is
    down, across = np.mgrid[0:height, 0:width]
    edge = np.minimum(np.minimum(across, width - 1 - across) / (0.14 * width), np.minimum(down, height - 1 - down) / (0.18 * height)).clip(0, 1)
    picture[..., 3] *= (1 - inside) * edge * edge * (3 - 2 * edge)
    Image.fromarray(picture.clip(0, 255).astype(np.uint8), "RGBA").save(OUT / "field-ground.webp", "WEBP", quality=88, method=6)


if __name__ == "__main__":
    drawn = {
        "lines": ("field-lines.webp", lines),
        # The photograph's repair: its middle at 0.499 of the width and 0.493 of the height (0.275 of the width), its
        # rim 0.452 of the width across, measured on the render; the hole is the two deepest steps.
        "analysis": ("repair-analysis.webp", lambda: analysis(centre=(0.499, 0.275), radius=0.052, rim=0.226)),
        "ground": ("field-ground.webp", ground),
    }
    for name in sys.argv[1:] or list(drawn):
        file, draw = drawn[name]
        draw()
        print(file, (OUT / file).stat().st_size // 1024, "KB")
