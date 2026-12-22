# /// script
# requires-python = "==3.13.*"
# dependencies = ["bpy==5.3.1", "numpy", "pillow"]
# ///
"""Renders the hero's triangle as a studio photograph (ADR-0228 amendments 6 and 8): the logo's Penrose triangle as a
moulded part in 2x2 twill carbon under a clear coat, path traced (Blender's Cycles, on the processor). Nothing here is a
photograph, so nothing is licensed.

    uv run scripts/site-tribar-render.py

writes public/assets/site/tribar-photo.webp, 1830 by 1710 px and cut out, and the same picture four more times with the
light moved left, right, up and down (tribar-photo-left.webp and so on): about five minutes a picture on four cores, and
the first run fetches Blender as a Python module, about 430 MB. `--light` makes one of the five; with it, `--out`, `--res`
(pixels to a beam's side) and `--samples` make a smaller or a quicker picture somewhere else.

The shape is the logo's: three square beams, each running on from the last one's end at a right angle, and a fourth short
piece nearer the eye, cut by a plane that holds the view's direction, which closes the corner no solid can close. It is
seen along (1, 1, 1), without perspective. The logo's mark is drawn a little wider than that view gives (246.24 by 201.02,
where three equal beams seen so make 1.155 to 1), so the object is made wider across the picture by WIDE: a stretch
across the view's direction, which leaves the closing of the corner as it was.

A path tracer would show that the triangle cannot be built: the piece that closes it is nearer the eye than the beam it
runs into, so a light at a place would light the two differently, and each beam would shadow and mirror the others. So:

  - every light is the same at every depth: the far light depends on direction alone, and a soft box is a band of light
    that runs along the view's direction without an end, so what a point of the object mirrors depends on where it is on
    the picture and which way its face looks, never on how near it is;
  - no piece casts a shadow on another, or is mirrored in another.

The corner that cannot be built is then lit exactly as the two that can.

It has to read as a solid all the same (amendment 8: lit from below and evenly, it read as a flat drawing). Three things
do that, and none of them depends on depth. The light comes from the upper left, so the three kinds of face the eye sees
take three tones: top, side, side in shade. The beams' edges are rounded wide enough to take a clean line of light. And
where a beam stands on the end of the last one, the face it stands on is shaded toward that corner, by a rule worked
out from where a point is along its own beam (see carbon): each beam has one such face, and the piece that closes the
triangle follows the same rule, so the three corners are shaded alike.

The cloth is a 2x2 twill built as a surface, not painted: two families of tows, each a height that goes over two and under
two, and at every point the higher of the two is the one seen. The tows are not perfect: each wanders a little from its
line, varies a little in width and in tone, and carries its own streaks, as a real cloth does. The material reads four
pictures of it: its height (the relief of the fibers and, faintly, of the coat over them), its tone, which family of tows
is on top (the fibers draw the light out across themselves, so the two families take it differently) and how smooth each
fiber is.
"""

import argparse
import math
import tempfile
from pathlib import Path

import bpy
import bmesh  # a part of Blender's module: there once bpy is
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "assets" / "site" / "tribar-photo.webp"

W = 1.0  # a beam's side
L = 5.0  # the triangle's side, corner to corner
RUN = L - W
EDGE = 0.07  # the rounding of a beam's edges, as a share of its side: wide enough to take a line of light
TOWS = 16  # tows across a beam's side: four repeats of the twill, so the cloth meets itself at every joint
WEAVE_TOWS = 16  # tows each way in the cloth's pictures; a multiple of the twill's period, 4
WEAVE_SIZE = 2048
WEAVE_SEED = 11
TOW_FILL = 0.992  # the share of its pitch a tow fills: a cured part's tows touch
TOW_OWN = 1.55  # how far each tow's tone is its own
# The picture: 6.1 by 5.7 beam sides, the object's middle at the picture's (the frame the page gives it, app/site.css).
FRAME = (6.1, 5.7)
# How much wider than the view gives the object is made, to the logo's mark: 1.0653 by the two outlines' proportions.
WIDE = 1.065
EYE = Vector((1, 1, 1)).normalized()
UP = Vector((0, 1, -1)).normalized()
SIDE = UP.cross(EYE).normalized()
PIVOT = Vector((5 * L / 6 - W / 3, L / 2, L / 6 + W / 3))
# The logo's triangle turns the other way round from the one built here: the picture mirrored left to right.
MIRROR = Matrix(((-1 / 3, 2 / 3, 2 / 3), (2 / 3, 2 / 3, -1 / 3), (2 / 3, -1 / 3, 2 / 3)))

# The light, from the upper left. Seen along (1, 1, 1) the object shows three kinds of face: they look up and right (along
# y, before the mirror), left (along x) and down and right (along z). To read as a solid each kind takes a tone of its
# own: the first is the lit top, the second the side, the third the side in shade. Two kinds of light give that, and both
# are the same at every depth, so the corner that cannot be built is lit as the two that can (see above).
#
# The far light is the room's ceiling: it depends on direction alone. For each kind of face, a strip of light round the
# direction that face mirrors to the eye (its strength, half width and half length in degrees, and the axis of the tows
# it lies across, which draw it out, so the two families of tows take it differently), and a wide fill round the same
# direction (strength, inner and outer half angle).
FAR = {
    "y": {"strip": (0.7, 6, 40), "tow": "x", "fill": (0.04, 25, 72)},
    "x": {"strip": (0.25, 6, 40), "tow": "z", "fill": (0.02, 25, 72)},
    "z": {"strip": (0.1, 6, 40), "tow": "y", "fill": (0.01, 25, 72)},
}
# The rounded edge between two kinds of face mirrors a direction between theirs: a narrow light there (strength, inner and
# outer half angle) is the clean line of light along each edge the eye sees from in front.
RIM = {"yz": (12.0, 3, 10), "xz": (8.0, 3, 10), "xy": (12.0, 3, 10)}
# The soft boxes: each a band of light for one kind of face, `away` beam sides from the picture's middle the way that
# face looks on the picture (`toward`, in degrees: 0 right, 90 up), `offset` to the left of that line and `width` wide;
# `soft` is the share of its half width that fades out at each edge. A face mirrors its box as a band across the picture,
# so the sheen rises and falls along each face, which a far light alone cannot do.
STUDIO = (
    {"toward": 60, "offset": -1.7, "away": 7.0, "width": 2.8, "power": 2.8, "soft": 0.75},
    {"toward": 180, "offset": -1.3, "away": 7.0, "width": 2.8, "power": 1.1, "soft": 0.75},
    {"toward": -60, "offset": -1.5, "away": 7.0, "width": 2.6, "power": 0.5, "soft": 0.75},
)
ROOM = 0.03  # the room's own light, from everywhere
# The shade in the corner where a beam stands on the end of the last one: how deep it is, and how high a wall it is
# worked out for, in beam sides (see carbon).
NOOK = 1.2
NOOK_WALL = 1.2
SWELL = 0.3  # the slow unevenness of a laid-up face, which lets the sheen wander a little
# The same picture with the whole studio moved a little across the picture: left, right, up and down. The page lays them
# over the first and shows each as far as the pointer is that way, so the light goes with the pointer over the carbon
# (components/site/hero.tsx). Moving the boxes across the picture keeps them the same along the view's direction.
REACH = 1.0  # how far the studio is moved, in beam sides
TILT = 7.0  # and how far the far light is turned with it, in degrees
LIGHTS = {"": (0.0, 0.0), "left": (-REACH, 0.0), "right": (REACH, 0.0), "up": (0.0, REACH), "down": (0.0, -REACH)}
FIBER = 0.16  # how much light a fiber gives back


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
    """One family of tows. `across` and `along` are in tows, 0 to WEAVE_TOWS. `crest` is where tow 0 rides highest, along
    its length; each next tow rides highest one tow further on, which is the twill's diagonal. Returns the surface's
    height, the tow's own tone, how far a point is across its tow (-1 to 1), its streaks, how high the tow floats there
    and how near the point is to the tow's crown."""
    # each tow wanders from its line and breathes in width, slowly along its length
    index = np.floor(across).astype(int) % WEAVE_TOWS
    wander = np.zeros_like(across)
    width = np.ones_like(across)
    shade = np.ones_like(across)
    streaks = np.zeros_like(across)
    for tow in range(WEAVE_TOWS):
        mine = index == tow
        if not mine.any():
            continue
        run = along[mine] / WEAVE_TOWS
        wander[mine] = 0.035 * periodic_noise(rng, 5, run)
        width[mine] = 1 + 0.05 * periodic_noise(rng, 4, run)
        shade[mine] = 1 + TOW_OWN * (0.07 * rng.uniform(-1, 1) + 0.04 * periodic_noise(rng, 6, run))
    # the tow a point belongs to, once the wander is taken off
    moved = across + wander
    index = np.floor(moved).astype(int) % WEAVE_TOWS
    middle = moved - np.floor(moved) - 0.5
    reach = middle / (0.5 * TOW_FILL * width)  # -1 to 1 across the tow's own width; beyond that is the gap
    inside = np.abs(reach) < 1
    # a flat rope: a wide flat crown that falls away fast at the two edges
    crown = np.where(inside, (1 - np.minimum(np.abs(reach), 1) ** 3.2) ** 0.55, 0.0)
    # over two, under two: a wave of period four along the tow, flattened on top where it floats over two tows
    wave = np.cos(2 * np.pi * (along - index - crest) / 4)
    float_ = np.sign(wave) * np.abs(wave) ** 0.62
    # the fibers: streaks that run the tow's length, fine across it, a few hundred to a tow in life and forty here
    for tow in range(WEAVE_TOWS):
        mine = index == tow
        if not mine.any():
            continue
        lanes = rng.uniform(-1, 1, 44)
        lane = np.clip(((reach[mine] + 1) / 2 * 44).astype(int), 0, 43)
        slow = periodic_noise(rng, 7, along[mine] / WEAVE_TOWS)
        streaks[mine] = 0.75 * lanes[lane] + 0.25 * slow * lanes[(lane * 7 + 3) % 44]
    height = 0.5 * float_ + 0.34 * crown + 0.012 * streaks * crown
    height = np.where(inside, height, -1.0)
    return height, shade, reach, streaks, float_, crown


def cloth(folder: Path) -> None:
    """The twill's four pictures, for the material: height, tone, which family is on top, and each fiber's smoothness."""
    step = WEAVE_TOWS / WEAVE_SIZE
    u, v = np.meshgrid((np.arange(WEAVE_SIZE) + 0.5) * step, (np.arange(WEAVE_SIZE) + 0.5) * step)
    rng = np.random.default_rng(WEAVE_SEED)
    # the tows that run down the picture (along v) and the tows that run across it (along u)
    down = family(rng, u, v, 0.0)
    level = family(rng, v, u, 3.0)
    top_down = down[0] >= level[0]
    pick = lambda a, b: np.where(top_down, a, b)
    height = pick(down[0], level[0])
    shade, _, streaks, float_, crown = (pick(a, b) for a, b in zip(down[1:], level[1:]))
    gap = height <= -0.99
    surface = np.where(gap, 0.0, height)  # the resin fills what gap there is
    relief = (surface - surface.min()) / (surface.max() - surface.min())
    lift = np.clip((float_ + 1) / 2, 0, 1)
    tone = shade * (0.74 + 0.26 * lift) * (0.82 + 0.18 * crown**0.8) * (1 + 0.2 * streaks)
    tone = np.where(gap, 0.25, np.clip(tone, 0, 1.3) / 1.3)
    smooth = np.where(gap, 0.5, 0.5 + 0.35 * np.clip(streaks, -1, 1))
    Image.fromarray(np.round(relief * 65535).astype(np.uint16)).save(folder / "height.png")
    Image.fromarray(np.round(tone * 255).astype(np.uint8), "L").save(folder / "tone.png")
    Image.fromarray(np.where(top_down, 255, 0).astype(np.uint8), "L").save(folder / "family.png")
    Image.fromarray(np.round(np.clip(smooth, 0, 1) * 255).astype(np.uint8), "L").save(folder / "rough.png")


def beam(scene, name: str, place, turn: int, cut: bool = False):
    """A beam in its own frame (along x from 0, W by W) with rounded edges, turned by `turn` thirds of a turn about the
    view's direction, put at `place` and made wider across the picture (WIDE). The cloth is laid by where a point is in
    the beam, before the widening, so it meets itself at every joint: a face that looks along z takes it by (x, y), one
    along x by (y, z), one along y by (z, x)."""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for vert in bm.verts:
        vert.co = Vector(((vert.co.x + 0.5) * L, (vert.co.y + 0.5) * W, (vert.co.z + 0.5) * W))
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=EDGE, offset_type="OFFSET", segments=4, profile=0.5, affect="EDGES")
    if cut:
        # the piece that closes the triangle: kept where x - y <= W, a plane that holds the view's direction
        everything = list(bm.verts) + list(bm.edges) + list(bm.faces)
        across = Vector((1, -1, 0)).normalized()
        made = bmesh.ops.bisect_plane(bm, geom=everything, plane_co=Vector((W, 0, 0)), plane_no=across, clear_outer=True, clear_inner=False)
        rim = [part for part in made["geom_cut"] if isinstance(part, bmesh.types.BMEdge)]
        bmesh.ops.edgeloop_fill(bm, edges=rim)
        for edge in rim:
            edge.smooth = False  # the cut is a sharp edge: its face must not bend the faces it meets
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    laid = bm.loops.layers.uv.new("cloth")
    nook = bm.loops.layers.uv.new("nook")
    for face in bm.faces:
        axis = max(range(3), key=lambda index: abs(face.normal[index]))
        # The next beam stands on this one's far end, on the side its second axis looks. For the shade in that corner:
        # how far along the beam a point is, and how far its face looks that way. And whether the face is one of the
        # beam's four flat ones (1) or part of a rounded edge (0): the cloth's relief is for the flat ones.
        looks = max(0.0, face.normal[1]) ** 2
        flat = 1.0 if max(abs(part) for part in face.normal) > 0.999 else 0.0
        for loop in face.loops:
            x, y, z = loop.vert.co
            loop[laid].uv = ((y, z), (z, x), (x, y))[axis]
            loop[nook].uv = (x / L, 0.25 * looks + 0.5 * flat)
        face.smooth = True
    for vert in bm.verts:
        a, b, c = vert.co
        turned = (Vector((a, b, c)), Vector((c, a, b)), Vector((b, c, a)))[turn]
        seen = MIRROR @ (turned + Vector(place) - PIVOT)
        vert.co = seen + SIDE * ((WIDE - 1) * seen.dot(SIDE))
    bmesh.ops.reverse_faces(bm, faces=list(bm.faces))  # the mirror turned them inside out
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    part = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(part)
    flat = part.modifiers.new("flat faces stay flat", "WEIGHTED_NORMAL")
    flat.keep_sharp = True
    flat.weight = 100
    flat.mode = "FACE_AREA"
    # no piece shadows, mirrors or lights another
    part.visible_shadow = part.visible_glossy = part.visible_diffuse = part.visible_transmission = False
    return part


def carbon(folder: Path):
    """The cloth as a material: fibers that are a dark metal and draw the light out across themselves, under clear resin."""
    material = bpy.data.materials.new("carbon")
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    node, link = tree.nodes.new, tree.links.new
    surface = node("ShaderNodeBsdfPrincipled")
    link(surface.outputs["BSDF"], node("ShaderNodeOutputMaterial").inputs["Surface"])
    laid = node("ShaderNodeUVMap")
    laid.uv_map = "cloth"
    scale = node("ShaderNodeMapping")
    scale.inputs["Scale"].default_value = (TOWS / WEAVE_TOWS,) * 3
    link(laid.outputs["UV"], scale.inputs["Vector"])

    def picture(name: str):
        read = node("ShaderNodeTexImage")
        read.image = bpy.data.images.load(str(folder / f"{name}.png"))
        read.image.colorspace_settings.name = "Non-Color"
        read.interpolation = "Cubic"
        read.extension = "REPEAT"
        link(scale.outputs["Vector"], read.inputs["Vector"])
        return read

    height, tone, family, rough = picture("height"), picture("tone"), picture("family"), picture("rough")

    colour = node("ShaderNodeMixRGB")
    colour.blend_type = "MULTIPLY"
    colour.inputs["Fac"].default_value = 1.0
    colour.inputs["Color1"].default_value = (FIBER, FIBER, FIBER * 1.03, 1)
    link(tone.outputs["Color"], colour.inputs["Color2"])
    link(colour.outputs["Color"], surface.inputs["Base Color"])
    surface.inputs["Metallic"].default_value = 1.0
    smoothness = node("ShaderNodeMapRange")
    smoothness.inputs["To Min"].default_value = 0.30
    smoothness.inputs["To Max"].default_value = 0.46
    link(rough.outputs["Color"], smoothness.inputs["Value"])
    link(smoothness.outputs["Result"], surface.inputs["Roughness"])
    # the sheen is drawn out across the fibers: a quarter turn between the two families of tows
    drawn = node("ShaderNodeMath")  # on a rounded edge the sheen is not drawn out: the edge takes one clean line of light
    drawn.operation = "MULTIPLY"
    drawn.inputs[1].default_value = 0.85
    along = node("ShaderNodeTangent")
    along.direction_type = "UV_MAP"
    along.uv_map = "cloth"
    link(along.outputs["Tangent"], surface.inputs["Tangent"])
    quarter = node("ShaderNodeMath")
    quarter.operation = "MULTIPLY"
    quarter.inputs[1].default_value = 0.25
    link(family.outputs["Color"], quarter.inputs[0])
    link(quarter.outputs["Value"], surface.inputs["Anisotropic Rotation"])
    # the slow unevenness of a laid-up face: the sheen wanders over it
    there = node("ShaderNodeNewGeometry")
    swell = node("ShaderNodeTexNoise")
    swell.inputs["Scale"].default_value = 0.9
    swell.inputs["Detail"].default_value = 1.0
    link(there.outputs["Position"], swell.inputs["Vector"])
    uneven = node("ShaderNodeBump")
    uneven.inputs["Strength"].default_value = SWELL
    uneven.inputs["Distance"].default_value = 0.25
    link(swell.outputs[0], uneven.inputs["Height"])
    # where a point is along its beam, how far its face looks at the next beam, and whether the face is a flat one
    corner = node("ShaderNodeUVMap")
    corner.uv_map = "nook"
    packed = node("ShaderNodeSeparateXYZ")
    link(corner.outputs["UV"], packed.inputs["Vector"])
    is_flat = node("ShaderNodeMath")
    is_flat.operation = "GREATER_THAN"
    is_flat.inputs[1].default_value = 0.4
    link(packed.outputs["Y"], is_flat.inputs[0])
    looks = node("ShaderNodeMath")  # 4 * (y - 0.5 * flat)
    looks.operation = "MULTIPLY_ADD"
    looks.inputs[1].default_value = -2.0
    link(is_flat.outputs["Value"], looks.inputs[0])
    four = node("ShaderNodeMath")
    four.operation = "MULTIPLY"
    four.inputs[1].default_value = 4.0
    link(packed.outputs["Y"], four.inputs[0])
    link(four.outputs["Value"], looks.inputs[2])
    link(is_flat.outputs["Value"], drawn.inputs[0])
    link(drawn.outputs["Value"], surface.inputs["Anisotropic"])
    relief_strength = node("ShaderNodeMath")
    relief_strength.operation = "MULTIPLY"
    relief_strength.inputs[1].default_value = 0.55
    link(is_flat.outputs["Value"], relief_strength.inputs[0])
    relief = node("ShaderNodeBump")
    link(relief_strength.outputs["Value"], relief.inputs["Strength"])
    relief.inputs["Distance"].default_value = 0.012
    link(height.outputs["Color"], relief.inputs["Height"])
    link(uneven.outputs["Normal"], relief.inputs["Normal"])
    link(relief.outputs["Normal"], surface.inputs["Normal"])

    # the resin: clear and smooth, with a tenth of the cloth's relief printed through and the slow waviness of a cured face
    surface.inputs["Coat Weight"].default_value = 1.0
    surface.inputs["Coat Roughness"].default_value = 0.035
    surface.inputs["Coat IOR"].default_value = 1.55
    place = node("ShaderNodeNewGeometry")
    wave = node("ShaderNodeTexNoise")
    wave.inputs["Scale"].default_value = 3.2
    wave.inputs["Detail"].default_value = 2.0
    link(place.outputs["Position"], wave.inputs["Vector"])
    waviness = node("ShaderNodeMath")
    waviness.operation = "MULTIPLY"
    waviness.inputs[1].default_value = 0.9
    link(wave.outputs[0], waviness.inputs[0])
    through = node("ShaderNodeMath")
    through.operation = "MULTIPLY_ADD"
    through.inputs[1].default_value = 0.10
    link(height.outputs["Color"], through.inputs[0])
    link(waviness.outputs["Value"], through.inputs[2])
    face = node("ShaderNodeBump")
    coat_strength = node("ShaderNodeMath")
    coat_strength.operation = "MULTIPLY"
    coat_strength.inputs[1].default_value = 0.25
    link(is_flat.outputs["Value"], coat_strength.inputs[0])
    link(coat_strength.outputs["Value"], face.inputs["Strength"])
    face.inputs["Distance"].default_value = 0.012
    link(through.outputs["Value"], face.inputs["Height"])
    link(face.outputs["Normal"], surface.inputs["Coat Normal"])

    # The shade in the corner where the next beam stands on this one: the share of the sky that beam hides from a point
    # `far` beam sides from it, as a wall NOOK_WALL high would. Worked out, not traced: no piece shadows another here
    # (see the top of the file), and the piece that closes the triangle takes the same shade by the same rule.
    far = node("ShaderNodeMath")  # RUN - x, in beam sides, never less than nothing
    far.operation = "MULTIPLY_ADD"
    far.inputs[1].default_value = -L
    far.inputs[2].default_value = RUN
    link(packed.outputs["X"], far.inputs[0])
    near = node("ShaderNodeMath")
    near.operation = "MAXIMUM"
    near.inputs[1].default_value = 0.0
    link(far.outputs["Value"], near.inputs[0])
    square = node("ShaderNodeMath")
    square.operation = "MULTIPLY_ADD"
    square.inputs[2].default_value = NOOK_WALL**2
    link(near.outputs["Value"], square.inputs[0])
    link(near.outputs["Value"], square.inputs[1])
    root = node("ShaderNodeMath")
    root.operation = "SQRT"
    link(square.outputs["Value"], root.inputs[0])
    ratio = node("ShaderNodeMath")
    ratio.operation = "DIVIDE"
    link(near.outputs["Value"], ratio.inputs[0])
    link(root.outputs["Value"], ratio.inputs[1])
    hidden = node("ShaderNodeMath")  # NOOK / 2 * (1 - ratio)
    hidden.operation = "MULTIPLY_ADD"
    hidden.inputs[1].default_value = -NOOK / 2
    hidden.inputs[2].default_value = NOOK / 2
    link(ratio.outputs["Value"], hidden.inputs[0])
    shade = node("ShaderNodeMath")
    shade.operation = "MULTIPLY"
    shade.use_clamp = True
    link(hidden.outputs["Value"], shade.inputs[0])
    link(looks.outputs["Value"], shade.inputs[1])
    dark = node("ShaderNodeBsdfDiffuse")
    dark.inputs["Color"].default_value = (0, 0, 0, 1)
    shaded = node("ShaderNodeMixShader")
    link(shade.outputs["Value"], shaded.inputs["Fac"])
    link(surface.outputs["BSDF"], shaded.inputs[1])
    link(dark.outputs["BSDF"], shaded.inputs[2])
    out = next(n for n in tree.nodes if n.bl_idname == "ShaderNodeOutputMaterial")
    for wire in list(out.inputs["Surface"].links):
        tree.links.remove(wire)
    link(shaded.outputs["Shader"], out.inputs["Surface"])
    return material


def soft_box(scene, name: str, moved, toward: float, offset: float, away: float, width: float, power: float, soft: float) -> None:
    """A band of light that is the same all along the view's direction (see STUDIO), `moved` across the picture. It
    stands `away` beam sides from the picture's middle the way `toward` (degrees: 0 right, 90 up), `offset` to the
    left of that line, and lies across it."""
    turn = math.radians(toward)
    ahead = SIDE * math.cos(turn) + UP * math.sin(turn)
    across = SIDE * -math.sin(turn) + UP * math.cos(turn)
    middle = ahead * away + across * offset + SIDE * moved[0] + UP * moved[1]
    half, far = width / 2, 600.0
    corners = [middle - across * half - EYE * far, middle + across * half - EYE * far, middle + across * half + EYE * far, middle - across * half + EYE * far]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(corner) for corner in corners], [], [(0, 1, 2, 3)])
    side = mesh.uv_layers.new(name="across")
    for index, at in enumerate([(0, 0), (1, 0), (1, 1), (0, 1)]):
        side.data[index].uv = at
    box = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(box)
    box.visible_camera = box.visible_shadow = False
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    tree = material.node_tree
    tree.nodes.clear()
    node, link = tree.nodes.new, tree.links.new
    # the band gives its light and hides nothing: the far light behind it is still seen through it
    light = node("ShaderNodeEmission")
    clear = node("ShaderNodeBsdfTransparent")
    both = node("ShaderNodeAddShader")
    link(light.outputs["Emission"], both.inputs[0])
    link(clear.outputs["BSDF"], both.inputs[1])
    link(both.outputs["Shader"], node("ShaderNodeOutputMaterial").inputs["Surface"])
    where = node("ShaderNodeUVMap")
    where.uv_map = "across"
    parts = node("ShaderNodeSeparateXYZ")
    link(where.outputs["UV"], parts.inputs["Vector"])
    # full in the middle, down to nothing at each edge, eased
    from_edge = node("ShaderNodeMath")
    from_edge.operation = "PINGPONG"
    from_edge.inputs[1].default_value = 0.5
    link(parts.outputs["X"], from_edge.inputs[0])
    fade = node("ShaderNodeMapRange")
    fade.interpolation_type = "SMOOTHERSTEP"
    fade.inputs["From Max"].default_value = max(1e-3, 0.5 * soft)
    fade.inputs["To Max"].default_value = power
    link(from_edge.outputs["Value"], fade.inputs["Value"])
    link(fade.outputs["Result"], light.inputs["Strength"])
    mesh.materials.append(material)


def render(out: Path, res: int, samples: int, moved=(0.0, 0.0)) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    cycles = scene.cycles
    cycles.device = "CPU"
    cycles.samples = samples
    cycles.use_adaptive_sampling = True
    cycles.adaptive_threshold = 0.01
    cycles.use_denoising = True
    cycles.max_bounces, cycles.glossy_bounces, cycles.diffuse_bounces = 6, 4, 2
    cycles.transparent_max_bounces = 8
    cycles.sample_clamp_indirect = 8
    cycles.pixel_filter_type = "BLACKMAN_HARRIS"
    scene.render.film_transparent = True  # the picture is cut out: the page's own ground is under it
    scene.render.resolution_x, scene.render.resolution_y = round(FRAME[0] * res), round(FRAME[1] * res)
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.render.image_settings.color_depth = "16"
    scene.view_settings.view_transform = "AgX"
    scene.view_settings.look = "AgX - Medium High Contrast"

    with tempfile.TemporaryDirectory() as scratch:
        folder = Path(scratch)
        cloth(folder)
        material = carbon(folder)
        for part in (
            beam(scene, "beam x", (0, 0, 0), 0),
            beam(scene, "beam y", (RUN, 0, 0), 1),
            beam(scene, "beam z", (RUN, RUN, 0), 2),
            beam(scene, "the piece that closes it", (RUN, RUN, RUN), 0, cut=True),
        ):
            part.data.materials.append(material)

        lens = bpy.data.cameras.new("camera")
        lens.type = "ORTHO"
        lens.ortho_scale = FRAME[0]
        lens.clip_start, lens.clip_end = 0.1, 400
        camera = bpy.data.objects.new("camera", lens)
        scene.collection.objects.link(camera)
        camera.matrix_world = Matrix.Translation(EYE * 60) @ Matrix((SIDE, UP, EYE)).transposed().to_4x4()
        scene.camera = camera

        for index, box in enumerate(STUDIO):
            soft_box(scene, f"soft box {index}", moved, **box)
        room = bpy.data.worlds.new("room")
        room.use_nodes = True
        tree = room.node_tree
        node, link = tree.nodes.new, tree.links.new
        ground = tree.nodes["Background"]
        ground.inputs["Color"].default_value = (1, 1, 1, 1)
        where = node("ShaderNodeTexCoord")
        axes = {"x": MIRROR @ Vector((1, 0, 0)), "y": MIRROR @ Vector((0, 1, 0)), "z": MIRROR @ Vector((0, 0, 1))}
        turn = Matrix.Rotation(math.radians(-TILT * moved[0]), 3, UP) @ Matrix.Rotation(math.radians(TILT * moved[1]), 3, SIDE)

        def mirrored(names: str) -> Vector:
            normal = sum((axes[name] for name in names), Vector()).normalized()
            return (turn @ (2 * normal.dot(EYE) * normal - EYE)).normalized()

        def toward(aim: Vector):
            dot = node("ShaderNodeVectorMath")
            dot.operation = "DOT_PRODUCT"
            dot.inputs[1].default_value = aim
            link(where.outputs["Generated"], dot.inputs[0])
            return dot.outputs["Value"]

        def eased(value, low: float, high: float, power: float):
            """`power` where `value` is over `high`, nothing under `low`."""
            lobe = node("ShaderNodeMapRange")
            lobe.interpolation_type = "SMOOTHERSTEP"
            lobe.inputs["From Min"].default_value = low
            lobe.inputs["From Max"].default_value = high
            lobe.inputs["To Min"].default_value = 0.0
            lobe.inputs["To Max"].default_value = power
            link(value, lobe.inputs["Value"])
            return lobe.outputs["Result"]

        def round_lobe(aim: Vector, power: float, inner: float, outer: float):
            return eased(toward(aim), math.cos(math.radians(outer)), math.cos(math.radians(inner)), power)

        def strip(aim: Vector, tow: Vector, power: float, half_width: float, half_length: float):
            """A strip of light round `aim`, long the way a tow along `tow` draws the light out, narrow the other way."""
            long = (turn @ tow).cross(aim).normalized()
            short = aim.cross(long).normalized()
            front = toward(aim)

            def off(axis: Vector, half: float):
                angle = node("ShaderNodeMath")
                angle.operation = "ARCTAN2"
                link(toward(axis), angle.inputs[0])
                link(front, angle.inputs[1])
                size = node("ShaderNodeMath")
                size.operation = "ABSOLUTE"
                link(angle.outputs["Value"], size.inputs[0])
                # full inside 0.55 of the half size, gone at 1.25 of it
                return eased(size.outputs["Value"], math.radians(half * 1.25), math.radians(half * 0.55), 1.0)

            both = node("ShaderNodeMath")
            both.operation = "MULTIPLY"
            link(off(long, half_length), both.inputs[0])
            link(off(short, half_width), both.inputs[1])
            ahead = eased(front, 0.0, 0.2, power)
            out = node("ShaderNodeMath")
            out.operation = "MULTIPLY"
            link(both.outputs["Value"], out.inputs[0])
            link(ahead, out.inputs[1])
            return out.outputs["Value"]

        parts = []
        for name, light in FAR.items():
            aim = mirrored(name)
            if light["strip"][0] > 0:
                parts.append(strip(aim, axes[light["tow"]], *light["strip"]))
            if light["fill"][0] > 0:
                parts.append(round_lobe(aim, *light["fill"]))
        for names, (power, inner, outer) in RIM.items():
            if power > 0:
                parts.append(round_lobe(mirrored(names), power, inner, outer))
        total = parts[0]
        for part in parts[1:]:
            add = node("ShaderNodeMath")
            add.operation = "ADD"
            link(total, add.inputs[0])
            link(part, add.inputs[1])
            total = add.outputs["Value"]
        base = node("ShaderNodeMath")
        base.operation = "ADD"
        base.inputs[1].default_value = ROOM
        link(total, base.inputs[0])
        link(base.outputs["Value"], ground.inputs["Strength"])
        scene.world = room

        scene.render.filepath = str(folder / "render.png")
        bpy.ops.render.render(write_still=True)
        picture = Image.open(folder / "render.png").convert("RGBA")
    out.parent.mkdir(parents=True, exist_ok=True)
    picture.save(out, "WEBP", quality=92, method=6)
    print(f"wrote {out} {picture.size[0]} by {picture.size[1]}")


def main() -> None:
    asked = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    asked.add_argument("--light", choices=["all", "centre", *[name for name in LIGHTS if name]], default="all", help="which of the five pictures")
    asked.add_argument("--out", type=Path, help="where to write the one picture asked for, in place of public/assets/site")
    asked.add_argument("--res", type=int, default=300, help="pixels to a beam's side")
    asked.add_argument("--samples", type=int, default=256)
    given = asked.parse_args()
    names = list(LIGHTS) if given.light == "all" else ["" if given.light == "centre" else given.light]
    if given.out and len(names) > 1:
        asked.error("--out is for one picture: name it with --light")
    for name in names:
        render(given.out or OUT.with_name(f"tribar-photo{'-' + name if name else ''}.webp"), given.res, given.samples, LIGHTS[name])


if __name__ == "__main__":
    main()
