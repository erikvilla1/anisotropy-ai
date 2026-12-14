# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow", "numpy"]
# ///
"""Draws the carbon cloth the hero's triangle is made of (ADR-0228 amendment 3): a 2x2 twill, as the three pictures a
physically based material reads. Nothing here is a photograph, so nothing is licensed.

    uv run scripts/site-weave.py

writes, to public/assets/site/, three pictures of the same sixteen by sixteen tows, each of which repeats at its edges:

  weave-tone.webp    how much light each point of the cloth gives back: a tow is a ribbon of thousands of fibers, brightest
                     along its crown and where it rides highest over the tow it crosses, dark in the gap beside it
  weave-normal.webp  the cloth's relief as a normal map: every tow a flat rope that rises over two tows and dives under two
  weave-grain.png    the direction across the fibers at each point (red and green) and how strongly the light is drawn
                     out that way (blue): what makes one family of tows light and the other dark, and swap as it turns

The cloth is built as a surface, not painted: two families of tows, each a height that goes over and under with the
twill's period of four, and at every point the higher of the two is the one seen. The tows are not perfect: each wanders
a little from its line, varies a little in width and in tone, and carries its own streaks, as a real cloth does.
"""

from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "public" / "assets" / "site"

TOWS = 16  # tows each way in the picture; a multiple of the twill's period, 4
SIZE = 1024  # pixels each way
OVER = 2  # drawn this many times larger and averaged down
SEED = 7


def periodic_noise(rng: np.random.Generator, knots: int, at: np.ndarray) -> np.ndarray:
    """A smooth random curve that repeats: `knots` random values round a ring, joined by cosine curves. `at` runs 0 to 1."""
    values = rng.uniform(-1, 1, knots)
    place = (at % 1.0) * knots
    low = np.floor(place).astype(int) % knots
    high = (low + 1) % knots
    part = place - np.floor(place)
    ease = (1 - np.cos(np.pi * part)) / 2
    return values[low] * (1 - ease) + values[high] * ease


def family(rng: np.random.Generator, across: np.ndarray, along: np.ndarray, crest: float):
    """One family of tows. `across` and `along` are in tows, 0 to TOWS. `crest` is where tow 0 rides highest, along its
    length; each next tow rides highest one tow further on, which is the twill's diagonal.
    Returns the surface's height, the tow's own tone and how far a point is from its tow's middle (-0.5 to 0.5)."""
    # each tow wanders from its line and breathes in width, slowly along its length
    index = np.floor(across).astype(int) % TOWS
    wander = np.zeros_like(across)
    width = np.ones_like(across)
    shade = np.ones_like(across)
    streaks = np.zeros_like(across)
    for tow in range(TOWS):
        mine = index == tow
        if not mine.any():
            continue
        run = along[mine] / TOWS
        wander[mine] = 0.035 * periodic_noise(rng, 5, run)
        width[mine] = 1 + 0.05 * periodic_noise(rng, 4, run)
        shade[mine] = 1 + 0.07 * rng.uniform(-1, 1) + 0.04 * periodic_noise(rng, 6, run)
    # the tow a point belongs to, once the wander is taken off
    moved = across + wander
    index = np.floor(moved).astype(int) % TOWS
    middle = moved - np.floor(moved) - 0.5
    reach = middle / (0.5 * 0.965 * width)  # -1 to 1 across the tow's own width; beyond that is the gap
    inside = np.abs(reach) < 1
    # a flat rope: a wide flat crown that falls away fast at the two edges
    crown = np.where(inside, (1 - np.minimum(np.abs(reach), 1) ** 3.2) ** 0.55, 0.0)
    # over two, under two: a wave of period four along the tow, flattened on top where it floats over two tows
    wave = np.cos(2 * np.pi * (along - index - crest) / 4)
    float_ = np.sign(wave) * np.abs(wave) ** 0.62
    # the fibers: streaks that run the tow's length, fine across it, a few hundred to a tow in life and forty here
    for tow in range(TOWS):
        mine = index == tow
        if not mine.any():
            continue
        lanes = rng.uniform(-1, 1, 44)
        lane = np.clip(((reach[mine] + 1) / 2 * 44).astype(int), 0, 43)
        slow = periodic_noise(rng, 7, along[mine] / TOWS)
        streaks[mine] = 0.75 * lanes[lane] + 0.25 * slow * lanes[(lane * 7 + 3) % 44]
    height = 0.5 * float_ + 0.34 * crown + 0.012 * streaks * crown
    height = np.where(inside, height, -1.0)
    return height, shade, reach, streaks, float_, crown


def build():
    n = SIZE * OVER
    step = TOWS / n
    u, v = np.meshgrid((np.arange(n) + 0.5) * step, (np.arange(n) + 0.5) * step)
    rng = np.random.default_rng(SEED)
    # the tows that run down the picture (along v) and the tows that run across it (along u)
    down = family(rng, u, v, 0.0)
    level = family(rng, v, u, 3.0)
    top_down = down[0] >= level[0]
    pick = lambda a, b: np.where(top_down, a, b)
    height = pick(down[0], level[0])
    shade, reach, streaks, float_, crown = (pick(a, b) for a, b in zip(down[1:], level[1:]))
    gap = height <= -0.99

    # tone: a little brighter on the crown and where the tow floats highest, darker in the dive under the next tow and in
    # the gap. Kept gentle: what makes a tow light or dark on the object is the light it mirrors, not paint.
    lift = np.clip((float_ + 1) / 2, 0, 1)
    tone = shade * (0.6 + 0.4 * lift ** 1.1) * (0.74 + 0.26 * crown ** 0.8) * (1 + 0.14 * streaks)
    tone = np.where(gap, 0.06, np.clip(tone, 0, 1.2) / 1.2)

    # relief, as slopes: the height is in tows, so the slope is too; the resin fills the gaps, so they are not pits
    surface = np.where(gap, -0.28, height)
    wrap = lambda field, axis: (np.roll(field, -1, axis) - np.roll(field, 1, axis)) / (2 * step)
    slope_u, slope_v = wrap(surface, 1), wrap(surface, 0)
    DEPTH = 0.2  # a tow is about a fifth as thick as it is wide
    nx, ny, nz = -slope_u * DEPTH, -slope_v * DEPTH, np.ones_like(surface)
    # the picture's rows run down while the texture's v runs up, so green is turned to match three.js's normal maps
    ny = -ny
    length = np.sqrt(nx * nx + ny * ny + nz * nz)
    normal = np.stack([nx / length, ny / length, nz / length], -1)

    # grain: the direction across the fibers. A tow that runs down the picture has its fibers along v, so across is u.
    strength = np.where(gap, 0.0, 0.86 + 0.14 * np.clip(crown, 0, 1))
    grain = np.stack([np.where(top_down, 1.0, 0.5), np.where(top_down, 0.5, 1.0), strength], -1)

    def small(field: np.ndarray) -> np.ndarray:
        shape = (SIZE, OVER, SIZE, OVER) + field.shape[2:]
        return field.reshape(shape).mean(axis=(1, 3))

    return small(tone), small(normal), small(grain)


def main():
    tone, normal, grain = build()
    OUT.mkdir(parents=True, exist_ok=True)
    grey = np.clip(np.round(255 * tone ** (1 / 2.2)), 0, 255).astype(np.uint8)  # kept as an sRGB picture
    Image.fromarray(grey, "L").convert("RGB").save(OUT / "weave-tone.webp", "WEBP", quality=90, method=6)
    length = np.linalg.norm(normal, axis=-1, keepdims=True)
    packed = np.clip(np.round(255 * (normal / length * 0.5 + 0.5)), 0, 255).astype(np.uint8)
    Image.fromarray(packed, "RGB").save(OUT / "weave-normal.webp", "WEBP", quality=94, method=6)
    Image.fromarray(np.clip(np.round(255 * grain), 0, 255).astype(np.uint8), "RGB").save(OUT / "weave-grain.png", optimize=True)
    for name in ("weave-tone.webp", "weave-normal.webp", "weave-grain.png"):
        print(name, (OUT / name).stat().st_size)


if __name__ == "__main__":
    main()
