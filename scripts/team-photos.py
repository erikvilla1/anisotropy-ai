# /// script
# requires-python = ">=3.11"
# dependencies = ["pillow", "numpy", "rembg[cpu]"]
# ///
"""Makes the team's portraits for the public page (ADR-0228 amendment 1; before that ADR-0057 amendment 2).

The five originals in public/assets/brand/Headshots/ were taken in five places, at five distances, in five lights, and no
crop makes them a set. So each person is cut from their photograph and all five are set the same way: in grey, the head
the same size and in the same place, on one ground, the logo's mist grey. Nothing in a face is changed: the cut only
removes what is behind the person (the `isnet-general-use` model, through rembg), and the grey is the photograph's own
light and dark, stretched to the same range for all five.

    uv run scripts/team-photos.py

writes the files lib/team.ts names, 800 by 1000 px, to public/assets/team/. The first run fetches the model (about
170 MB) to ~/.u2net. For each portrait the table gives where the top of the head and the chin are and where the face's
middle is across the picture, as shares of the original's height and width; they were read off the originals by eye. The
originals are not changed.
"""

from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps
from rembg import new_session, remove

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "public" / "assets" / "brand" / "Headshots"
OUT = ROOT / "public" / "assets" / "team"
SIZE = (800, 1000)
# The head, from its top to the chin, takes this share of the frame's height, and its top stands this far above the
# frame's top edge (a close crop, the same for all five; one original has no room over the head at all).
HEAD = 0.56
OVER = 0.02
# The ground: the logo's mist grey, a little lighter at the top than at the foot (app/site.css, --an-mist-hi and -lo).
GROUND_TOP = (227, 230, 234)
GROUND_FOOT = (188, 193, 201)
# The person's own greys are stretched so their darkest and lightest hundredth land here.
LOW, HIGH = 14, 238

# file, name on the card, top of the head, chin (shares of the height), the face's middle (share of the width)
PORTRAITS = [
    ("AIAA-V-Christopher-5.jpg", "christopher-valerio", 0.125, 0.519, 0.519),
    ("Erik.jpeg", "erik-villa", 0.208, 0.491, 0.514),
    ("IMG_7003.JPG", "kai-saucedo", 0.071, 0.484, 0.463),
    ("Jus.jpeg", "jusung-park", 0.183, 0.561, 0.493),
    ("Tab.jpg", "tabassum-zaman", 0.000, 0.537, 0.512),
]


def ground() -> Image.Image:
    rows = np.linspace(0, 1, SIZE[1])[:, None, None]
    picture = np.array(GROUND_TOP) * (1 - rows) + np.array(GROUND_FOOT) * rows
    return Image.fromarray(np.broadcast_to(picture, (SIZE[1], SIZE[0], 3)).astype(np.uint8), "RGB")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    session = new_session("isnet-general-use")
    for file, name, top, chin, middle in PORTRAITS:
        original = ImageOps.exif_transpose(Image.open(SOURCE / file)).convert("RGB")
        if max(original.size) > 2400:
            original.thumbnail((2400, 2400), Image.LANCZOS)
        width, height = original.size
        cut = remove(original, session=session, post_process_mask=True)
        alpha = cut.getchannel("A").filter(ImageFilter.GaussianBlur(0.8))
        grey = np.asarray(original.convert("L")).astype(np.float32)
        inside = grey[np.asarray(alpha) > 200]
        low, high = np.percentile(inside, [1, 99])
        grey = np.clip((grey - low) / max(high - low, 1) * (HIGH - LOW) + LOW, 0, 255).astype(np.uint8)
        person = Image.merge("LA", (Image.fromarray(grey, "L"), alpha))

        scale = HEAD * SIZE[1] / ((chin - top) * height)
        person = person.resize((round(width * scale), round(height * scale)), Image.LANCZOS)
        left = round(SIZE[0] / 2 - middle * width * scale)
        up = round(-OVER * SIZE[1] - top * height * scale)
        portrait = ground()
        portrait.paste(person.convert("RGBA"), (left, up), person.getchannel("A"))
        # Does the person reach the frame's foot and not show a cut edge inside it?
        if up + person.height < SIZE[1]:
            print(f"  note: {name} ends {SIZE[1] - up - person.height} px above the frame's foot")
        target = OUT / f"{name}.jpg"
        portrait.save(target, "JPEG", quality=86, optimize=True, progressive=True)
        print(f"{target.relative_to(ROOT)}: {target.stat().st_size // 1024} KB from {file} ({width} by {height}), scale {scale:.2f}")


if __name__ == "__main__":
    main()
