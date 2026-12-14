# /// script
# requires-python = "==3.13.*"
# dependencies = ["bpy==5.3.1", "numpy", "pillow"]
# ///
"""Renders the hero's triangle as a studio photograph (ADR-0228 amendment 6): the logo's Penrose triangle as a moulded
part in 2x2 twill carbon under a clear coat, path traced (Blender's Cycles, on the processor). Nothing here is a
photograph, so nothing is licensed.

    uv run scripts/site-tribar-render.py

writes public/assets/site/tribar-photo.webp, 1830 by 1710 px and cut out, and the same picture four more times with the
studio's light moved left, right, up and down (tribar-photo-left.webp and so on): about four minutes a picture on four
cores, and the first run fetches Blender as a Python module, about 430 MB. `--light` makes one of the five; with it,
`--out`, `--res` (pixels to a beam's side) and `--samples` make a smaller or a quicker picture somewhere else.

The shape is the logo's: three square beams, each running on from the last one's end at a right angle, and a fourth short
piece nearer the eye, cut by a plane that holds the view's direction, which closes the corner no solid can close. It is
seen along (1, 1, 1), without perspective. The logo's mark is drawn a little wider than that view gives (246.24 by 201.02,
where three equal beams seen so make 1.155 to 1), so the object is made wider across the picture by WIDE: a stretch
across the view's direction, which leaves the closing of the corner as it was.

A path tracer would show that the triangle cannot be built: the piece that closes it is nearer the eye than the beam it
runs into, so a light at a place would light the two differently, and each beam would shadow and mirror the others. So:

  - every light is the same all along the view's direction: a soft box here is a band of light that runs that way without
    an end, and what a point of the object mirrors then depends on where it is on the picture, never on how near it is;
  - no piece casts a shadow on another, or is mirrored in another.

The corner that cannot be built is then lit exactly as the two that can.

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
EDGE = 0.05  # the rounding of a beam's edges, as a share of its side
TOWS = 12  # tows across a beam's side: three repeats of the twill, so the cloth meets itself at every joint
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

# The studio. Each soft box is a band of light at `angle` degrees round the object as the picture sees it (0 to the right,
# 90 up), `away` beam sides from its middle and `width` wide; `soft` is the share of its half width that fades out at each
# edge. A face mirrors a box as a band across itself, so each of the three kinds of face (they look up and right, left,
# and down and right) has a box near its own direction, of its own strength: one face of each beam takes a sheen that
# falls off along it, the other stays dark and shows its cloth. The three narrow ones are what the rounded edges catch.
STUDIO = (
    {"angle": 82, "away": 4.6, "width": 2.8, "power": 6.5, "soft": 1.0},
    {"angle": 158, "away": 5.2, "width": 2.8, "power": 3.4, "soft": 1.0},
    {"angle": 292, "away": 5.2, "width": 2.6, "power": 2.0, "soft": 1.0},
    {"angle": 125, "away": 9.0, "width": 0.6, "power": 22.0, "soft": 0.6},
    {"angle": 355, "away": 9.0, "width": 0.6, "power": 10.0, "soft": 0.6},
    {"angle": 235, "away": 9.0, "width": 0.6, "power": 5.0, "soft": 0.6},
)
ROOM = 0.045  # the room's own light, from everywhere
# The same picture with the whole studio moved a little across the picture: left, right, up and down. The page lays them
# over the first and shows each as far as the pointer is that way, so the light goes with the pointer over the carbon
# (components/site/hero.tsx). Moving the boxes across the picture keeps them the same along the view's direction.
REACH = 1.0  # how far the studio is moved, in beam sides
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
    for face in bm.faces:
        axis = max(range(3), key=lambda index: abs(face.normal[index]))
        for loop in face.loops:
            x, y, z = loop.vert.co
            loop[laid].uv = ((y, z), (z, x), (x, y))[axis]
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
    surface.inputs["Anisotropic"].default_value = 0.85
    along = node("ShaderNodeTangent")
    along.direction_type = "UV_MAP"
    along.uv_map = "cloth"
    link(along.outputs["Tangent"], surface.inputs["Tangent"])
    quarter = node("ShaderNodeMath")
    quarter.operation = "MULTIPLY"
    quarter.inputs[1].default_value = 0.25
    link(family.outputs["Color"], quarter.inputs[0])
    link(quarter.outputs["Value"], surface.inputs["Anisotropic Rotation"])
    relief = node("ShaderNodeBump")
    relief.inputs["Strength"].default_value = 0.55
    relief.inputs["Distance"].default_value = 0.012
    link(height.outputs["Color"], relief.inputs["Height"])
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
    face.inputs["Strength"].default_value = 0.25
    face.inputs["Distance"].default_value = 0.012
    link(through.outputs["Value"], face.inputs["Height"])
    link(face.outputs["Normal"], surface.inputs["Coat Normal"])
    return material


def soft_box(scene, name: str, moved, angle: float, away: float, width: float, power: float, soft: float) -> None:
    """A band of light that is the same all along the view's direction (see STUDIO), `moved` across the picture."""
    turn = math.radians(angle)
    middle = SIDE * (math.cos(turn) * away + moved[0]) + UP * (math.sin(turn) * away + moved[1])
    across = SIDE * -math.sin(turn) + UP * math.cos(turn)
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
    light = node("ShaderNodeEmission")
    link(light.outputs["Emission"], node("ShaderNodeOutputMaterial").inputs["Surface"])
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
        room.node_tree.nodes["Background"].inputs["Color"].default_value = (ROOM, ROOM, ROOM, 1)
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
