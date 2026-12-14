"use client";

import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { turnsAt } from "@/lib/site-graphics";
import { weave, WEAVE_TOWS } from "@/lib/site-media";

/* The logo's triangle as an object (ADR-0228 amendments 1 and 2). The mark is a Penrose triangle: three square beams that
 * each meet the next at a right angle and still close into a triangle, which no solid can do. It can be built honestly,
 * though, and looked at from the one direction where it closes: along the diagonal of the three beams' axes. So:
 *
 *   beam X runs along x, beam Y along y from X's far end, beam Z along z from Y's far end. Z's far end is then nearer the
 *   eye than X's near end by exactly a multiple of the view's direction (1, 1, 1), and covers it.
 *
 * What makes the fake corner read as the other two is one more piece at Z's far end: the first stretch of beam X again,
 * moved toward the eye, and cut by a plane that holds the view's direction (x - y = W), so the cut is seen edge-on and the
 * piece runs into the real beam X behind it without a seam. Turned away from that one direction the object is three beams
 * and a stub, which is the point: what it is depends on the direction it is seen from, and that is the company's name.
 *
 * The object is one rigid thing and stays whole (amendment 2): it rests as the logo, then goes once round the screen's
 * upright, which shows what it is made of, and closes into the logo again. The page's scroll takes it round once more.
 *
 * Each beam is woven carbon, made to look like the real thing (amendment 3): a 2x2 twill whose tows run along and across
 * the beam, under a coat of clear resin, lit by a photographer's soft boxes. The cloth is three pictures of one surface
 * (scripts/site-weave.py); the fibers are a metal that draws the light out across themselves, so the two families of tows
 * take the light differently and trade places as the object turns. Beams Y and Z are beam X turned by a third and two
 * thirds of a turn about the view's direction, so the picture has the triangle's own three-fold symmetry. */

const W = 1; // a beam's side
const L = 5.1; // the triangle's side, corner to corner
const RUN = L - W; // a beam's own length: the corner belongs to the beam that leaves it
/** Tows across a beam's side: the cloth's scale. Six repeats of the twill, which repeats every four tows; a real 3K cloth
 * on a bar this size would have a few more, and these still read as tows on a laptop's screen. */
const TOWS = 24;
/** The rounding of a beam's edges, as a share of its side: what catches the light along every edge. */
const EDGE = 0.036;
/** How much of the canvas's half width the object may take while it turns. */
const ROOM = 0.95;
/** The view's direction, from the object to the eye, and the screen's up for it: with this up, beam X lies level. */
const EYE = new THREE.Vector3(1, 1, 1).normalize();
const UP = new THREE.Vector3(0, 1, -1).normalize();
const SIDE = new THREE.Vector3().crossVectors(UP, EYE).normalize();
/** A third of a turn about the view's direction takes x to y, y to z and z to x. */
const THIRD = new THREE.Quaternion().setFromAxisAngle(EYE, (2 * Math.PI) / 3);
const TWO_THIRDS = new THREE.Quaternion().setFromAxisAngle(EYE, (4 * Math.PI) / 3);
/** The point the object turns about: the triangle's middle on the screen, at the beams' mean depth. */
const PIVOT = new THREE.Vector3((5 * L) / 6 - W / 3, L / 2, L / 6 + W / 3);
/** The logo's triangle turns the other way round from the one built above (each of its beams owns the corner it leaves going
 * clockwise). A mirror in the plane that holds the view's direction and the screen's upright mirrors the picture left to
 * right and nothing else: v - 2 (v . s) s, with s the screen's level. */
const MIRROR = new THREE.Matrix4().set(-1 / 3, 2 / 3, 2 / 3, 0, 2 / 3, 2 / 3, -1 / 3, 0, 2 / 3, -1 / 3, 2 / 3, 0, 0, 0, 0, 1);

/** What the page tells the object, read every frame: how far the visitor is through the stage (0 at the hero, 1 at its
 * end), and whether to draw at all. */
export type TribarLive = {
  progress: number;
  seen: boolean;
  /** Where the pointer is over the window, from -1 to 1 each way, and when it last moved (ms, performance.now()). A nudge
   * of the pointer turns the object a little while it rests; left alone it settles back into the logo. */
  pointer?: { x: number; y: number; at: number };
};

const clamp = (x: number) => Math.min(1, Math.max(0, x));

/** The object's corners as the screen sees them at rest: across, up and toward the eye, from the point it turns about. */
const CORNERS: readonly THREE.Vector3[] = (() => {
  const corners: THREE.Vector3[] = [];
  const place = (at: THREE.Vector3, turn: THREE.Quaternion | null, length: number) => {
    for (const x of [0, length]) for (const y of [0, W]) for (const z of [0, W]) {
      const corner = new THREE.Vector3(x, y, z);
      if (turn) corner.applyQuaternion(turn);
      corner.add(at).sub(PIVOT).applyMatrix4(MIRROR);
      corners.push(new THREE.Vector3(corner.dot(SIDE), corner.dot(UP), corner.dot(EYE)));
    }
  };
  place(new THREE.Vector3(0, 0, 0), null, RUN);
  place(new THREE.Vector3(RUN, 0, 0), THIRD, RUN);
  place(new THREE.Vector3(RUN, RUN, 0), TWO_THIRDS, RUN);
  place(new THREE.Vector3(RUN, RUN, RUN), null, 2 * W);
  return corners;
})();

/** Half the object's width on the screen once it has turned by `yaw` about the screen's upright. Seen as the logo it is
 * about 5 across; seen from the side it is nearly twice that, because the three beams run a long way toward the eye. */
function halfWidth(yaw: number): number {
  const cos = Math.cos(yaw), sin = Math.sin(yaw);
  let widest = 0;
  for (const corner of CORNERS) widest = Math.max(widest, Math.abs(corner.x * cos + corner.z * sin));
  return widest;
}

/** The smaller of two sizes, without the corner where one takes over from the other. */
const softMin = (a: number, b: number, sharp = 22) => -Math.log(Math.exp(-sharp * a) + Math.exp(-sharp * b)) / sharp;

/** The studio the object stands in, as the picture of everything round it that a shiny thing mirrors: a dim room and a
 * few soft boxes, each a patch of light that is full inside `inner` degrees of its middle and gone by `outer`. They are
 * placed by where they are for the eye (to the right, up, toward the eye), because the eye does not move; the object
 * turns under them.
 *
 * Where they are is worked out from the logo. A fiber draws the light out across itself, so a tow shines when there is
 * light in the direction the eye's own would go if it bounced off a rod laid along the tow. For the three ways the tows
 * run (along x, y and z) those are three places in front of the object: to the right, up to the left, and down to the
 * left. A different light in each gives every face two tones, since each face has tows of two of the three kinds, and
 * gives the three kinds of face three different pairs. The clear coat over the cloth is a plain mirror, and mirrors three
 * places a little behind the object; a rim light in two of them lays a sheen on the faces that look up and to the left. */
const STUDIO: readonly { at: [number, number, number]; inner: number; outer: number; power: number }[] = [
  { at: [-0.62, 0.74, 0.26], inner: 7, outer: 40, power: 0.95 }, // the key: tows along z
  { at: [0.9, 0.2, 0.38], inner: 6, outer: 36, power: 0.4 }, // the fill: tows along x
  { at: [-0.47, -0.82, 0.33], inner: 10, outer: 50, power: 0.075 }, // the floor's own light: tows along y
  { at: [0.36, 0.9, -0.25], inner: 3, outer: 17, power: 3.6 }, // rim, mirrored by the coat of the faces that look up
  { at: [-0.9, 0.2, -0.38], inner: 3, outer: 15, power: 2.2 }, // rim, mirrored by the coat of the faces that look left
  { at: [-0.35, 0.4, 0.85], inner: 6, outer: 34, power: 0.42 }, // up and left of the camera: a face turned to the eye
  { at: [0, 0, 1], inner: 10, outer: 75, power: 0.14 }, // round the camera, wide and low
  { at: [0, 1, 0.2], inner: 20, outer: 100, power: 0.06 }, // the ceiling
];
const ROOM_LIGHT = 0.026;
/** The studio's walls: a low band of light all the way round at the eye's height, gone by WALL_RISE degrees above and
 * below it. Without it a face that mirrors the room between two soft boxes goes black as the object turns. */
const WALL_LIGHT = 0.085;
const WALL_RISE = 34;
/** How far away the soft boxes are, in beam sides. The room is mirrored as a room of this size about the object, and
 * not as one infinitely far away: so a flat face does not mirror one tone from edge to edge, but a soft box's light
 * falling off across it, as a face a hand's breadth from a soft box does. */
const ROOM_RADIUS = 5.2;

function studio(): THREE.DataTexture {
  const width = 256, height = 128;
  const data = new Uint16Array(width * height * 4);
  const lights = STUDIO.map((light) => ({
    to: new THREE.Vector3().addScaledVector(SIDE, light.at[0]).addScaledVector(UP, light.at[1]).addScaledVector(EYE, light.at[2]).normalize(),
    full: Math.cos((light.inner * Math.PI) / 180),
    none: Math.cos((light.outer * Math.PI) / 180),
    power: light.power,
  }));
  const one = THREE.DataUtils.toHalfFloat(1);
  const way = new THREE.Vector3();
  const wallGone = Math.sin((WALL_RISE * Math.PI) / 180);
  for (let y = 0; y < height; y += 1) {
    const rise = ((y + 0.5) / height - 0.5) * Math.PI;
    for (let x = 0; x < width; x += 1) {
      const round = ((x + 0.5) / width - 0.5) * 2 * Math.PI;
      way.set(Math.cos(round) * Math.cos(rise), Math.sin(rise), Math.sin(round) * Math.cos(rise));
      const off = clamp(1 - Math.abs(way.dot(UP)) / wallGone);
      let light = ROOM_LIGHT + WALL_LIGHT * off * off * (3 - 2 * off);
      for (const box of lights) {
        const part = clamp((way.dot(box.to) - box.none) / (box.full - box.none));
        light += box.power * part * part * (3 - 2 * part);
      }
      const at = (y * width + x) * 4;
      data[at] = data[at + 1] = data[at + 2] = THREE.DataUtils.toHalfFloat(light);
      data[at + 3] = one;
    }
  }
  const picture = new THREE.DataTexture(data, width, height, THREE.RGBAFormat, THREE.HalfFloatType);
  picture.mapping = THREE.EquirectangularReflectionMapping;
  picture.colorSpace = THREE.LinearSRGBColorSpace;
  picture.minFilter = picture.magFilter = THREE.LinearFilter;
  picture.needsUpdate = true;
  return picture;
}

/** Two things the material is told that three.js does not do by itself, both so that the logo stays closed.
 *
 * The one light that moves is a point of light, so its sheen falls off across a face. For it every surface is taken to lie
 * in the plane of the screen through the object's middle: then the stub at the fake corner, which is nearer the eye than
 * the beam it runs into, is lit exactly as that beam is.
 *
 * And the room is mirrored as a room of a size (ROOM_RADIUS) about that same plane: the mirrored ray leaves the point of
 * the screen it is drawn at, and what it shows is where it meets the room's wall. Depth is left out here too, for the
 * same reason. */
const IN_THE_STUDIO = (shader: { fragmentShader: string }) => {
  shader.fragmentShader = shader.fragmentShader
    .replace(
      "#include <lights_fragment_begin>",
      THREE.ShaderChunk.lights_fragment_begin.replace("vec3 geometryPosition = - vViewPosition;", "vec3 geometryPosition = vec3( - vViewPosition.xy, -40.0 );"),
    )
    .replace(
      "#include <envmap_physical_pars_fragment>",
      THREE.ShaderChunk.envmap_physical_pars_fragment.replace(
        "reflectVec = transformDirectionByInverseViewMatrix( reflectVec, viewMatrix );",
        `{
				vec3 fromHere = vec3( - vViewPosition.xy, 0.0 );
				float along = dot( fromHere, reflectVec );
				float reach = - along + sqrt( max( 0.0, along * along - dot( fromHere, fromHere ) + ${(ROOM_RADIUS * ROOM_RADIUS).toFixed(2)} ) );
				reflectVec = normalize( fromHere + reach * reflectVec );
			}
			reflectVec = transformDirectionByInverseViewMatrix( reflectVec, viewMatrix );`,
      ),
    );
};

type Cloth = { tone: THREE.Texture; normal: THREE.Texture; grain: THREE.Texture };

/** The cloth's three pictures, fetched once. Until they are all here there is nothing to draw, and the still stands. */
function useCloth(): Cloth | null {
  const [cloth, setCloth] = useState<Cloth | null>(null);
  const sharpest = useThree((state) => state.gl.capabilities.getMaxAnisotropy());
  useEffect(() => {
    let gone = false;
    const loader = new THREE.TextureLoader();
    const lay = (texture: THREE.Texture, colour: boolean) => {
      texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
      // the pictures hold WEAVE_TOWS tows each way, and a beam's side takes TOWS of them
      texture.repeat.setScalar(TOWS / WEAVE_TOWS);
      // the faces lie at a slant to the eye, where a plainly filtered cloth goes to mush
      texture.anisotropy = Math.min(16, sharpest);
      texture.colorSpace = colour ? THREE.SRGBColorSpace : THREE.NoColorSpace;
      return texture;
    };
    Promise.all([loader.loadAsync(weave.tone.src), loader.loadAsync(weave.normal.src), loader.loadAsync(weave.grain.src)])
      .then(([tone, normal, grain]) => {
        const made = { tone: lay(tone, true), normal: lay(normal, false), grain: lay(grain, false) };
        if (gone) Object.values(made).forEach((texture) => texture.dispose());
        else setCloth(made);
      })
      .catch(() => undefined); // without its cloth the scene draws nothing and the still stays
    return () => {
      gone = true;
    };
  }, [sharpest]);
  useEffect(() => () => {
    if (cloth) Object.values(cloth).forEach((texture) => texture.dispose());
  }, [cloth]);
  return cloth;
}

/** The cloth as a material, and the same again cut by the stub's plane.
 *
 * The fibers are drawn as a metal, which is how carbon looks: it gives back almost no light of its own colour, only what
 * it mirrors, and it mirrors it drawn out across the fibers (anisotropy, by the grain picture). So a tow is light where a
 * soft box stands across it and near black where none does. Over the cloth is the resin: a clear coat, smooth but not
 * glass, that follows the weave very slightly, as a cured laminate's face does. */
function useCarbon(cloth: Cloth | null, cut: THREE.Plane) {
  return useMemo(() => {
    if (!cloth) return null;
    const whole = new THREE.MeshPhysicalMaterial({
      color: "#6c6f74",
      map: cloth.tone,
      metalness: 1,
      roughness: 0.4,
      normalMap: cloth.normal,
      normalScale: new THREE.Vector2(0.9, 0.9),
      anisotropy: 0.9,
      anisotropyMap: cloth.grain,
      clearcoat: 1,
      clearcoatRoughness: 0.17,
      clearcoatNormalMap: cloth.normal,
      clearcoatNormalScale: new THREE.Vector2(0.05, 0.05),
    });
    whole.onBeforeCompile = IN_THE_STUDIO;
    const stub = whole.clone();
    stub.onBeforeCompile = IN_THE_STUDIO;
    stub.clippingPlanes = [cut];
    return { whole, stub };
  }, [cloth, cut]);
}

/** A beam's shape, in the beam's own frame: it runs along x from 0, and is W by W across. The cloth is laid flat on each
 * of its faces at the same scale, its tows along and across the beam, a whole number of them to a side. */
function beamShape(length: number) {
  const shape = new RoundedBoxGeometry(length, W, W, 5, EDGE);
  const position = shape.attributes.position, uv = shape.attributes.uv;
  const perFace = position.count / 6;
  for (let index = 0; index < position.count; index += 1) {
    const x = position.getX(index) + length / 2, y = position.getY(index) + W / 2, z = position.getZ(index) + W / 2;
    const face = Math.floor(index / perFace); // two ends, then the two faces across y, then the two across z
    if (face < 2) uv.setXY(index, z, y);
    else if (face < 4) uv.setXY(index, x, z);
    else uv.setXY(index, x, y);
  }
  uv.needsUpdate = true;
  shape.translate(length / 2, W / 2, W / 2);
  return shape;
}

function Object3D({ live, onCloth }: { live: TribarLive; onCloth?: () => void }) {
  const turn = useRef<THREE.Group>(null);
  const body = useRef<THREE.Group>(null);
  const sweep = useRef<THREE.PointLight>(null);
  const clock = useRef(0);
  const nudge = useRef({ x: 0, y: 0 });
  const told = useRef(-1);
  /* The stub's cut: the plane x - y = W in the object's own frame, kept in the world's frame every frame. */
  const cut = useMemo(() => new THREE.Plane(), []);
  const own = useMemo(() => new THREE.Plane(new THREE.Vector3(-1, 1, 0).normalize(), W / Math.SQRT2), []);
  const cloth = useCloth();
  const carbon = useCarbon(cloth, cut);
  const shape = useMemo(() => beamShape(RUN), []);
  const stubInside = useMemo(() => new THREE.MeshBasicMaterial({ color: "#0b0c0e", side: THREE.BackSide, clippingPlanes: [cut] }), [cut]);
  /* The face the cut leaves on the stub, closed with the same cloth: a rectangle, a beam's side one way and its diagonal
   * the other, in the cut's own plane. From the logo's direction it is seen edge-on, so it is not seen. */
  const cap = useMemo(() => {
    const face = new THREE.PlaneGeometry(W * Math.SQRT2 - EDGE, W - EDGE);
    const uv = face.attributes.uv;
    for (let index = 0; index < uv.count; index += 1) uv.setXY(index, uv.getX(index) * Math.SQRT2, uv.getY(index));
    const along = new THREE.Vector3(1, 1, 0).normalize(), across = new THREE.Vector3(0, 0, 1), out = new THREE.Vector3(1, -1, 0).normalize();
    // the plane's own x, y and normal are (along, across, along x across), and the last must point out of the stub
    const facing = new THREE.Vector3().crossVectors(along, across);
    if (facing.dot(out) < 0) along.negate();
    face.applyMatrix4(new THREE.Matrix4().makeBasis(along, across, new THREE.Vector3().crossVectors(along, across)));
    face.translate(1.5 * W, 0.5 * W, 0.5 * W);
    return face;
  }, []);
  const { camera, size, gl, scene, invalidate } = useThree();

  /* The studio, turned into the blurred copies of itself a rough surface mirrors, and given to the scene as its light. */
  useLayoutEffect(() => {
    const picture = studio();
    const maker = new THREE.PMREMGenerator(gl);
    const room = maker.fromEquirectangular(picture);
    scene.environment = room.texture;
    picture.dispose();
    maker.dispose();
    invalidate();
    return () => {
      scene.environment = null;
      room.dispose();
    };
  }, [gl, scene, invalidate]);
  useEffect(() => {
    if (carbon) onCloth?.();
  }, [carbon, onCloth]);

  useLayoutEffect(() => {
    gl.localClippingEnabled = true;
    camera.up.copy(UP);
    camera.position.copy(EYE).multiplyScalar(40);
    camera.lookAt(0, 0, 0);
    // The triangle is about 5 units wide and 4.3 tall on the screen at rest: room for it, and a margin.
    const ortho = camera as THREE.OrthographicCamera;
    ortho.zoom = Math.min(size.width / 6.1, size.height / 5.7);
    ortho.updateProjectionMatrix();
    invalidate();
  }, [camera, size, gl, invalidate]);

  useFrame((state, delta) => {
    const still = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (!still) clock.current += Math.min(delta, 0.1);
    const turns = still ? 0 : turnsAt(clock.current, live.progress);
    const yaw = turns * 2 * Math.PI;
    // How nearly the object is the logo just now: 1 at rest, 0 once it has turned a little.
    const off = Math.abs(turns - Math.round(turns));
    const rest = 1 - clamp(off / 0.04);
    // The pointer's nudge, while it rests: followed while the pointer moves, let go of a little after it stops.
    const pointer = live.pointer;
    if (pointer && !still) {
      const idle = (performance.now() - pointer.at) / 1000;
      const hold = (idle < 0.7 ? 1 : Math.exp(-(idle - 0.7) * 2.4)) * rest;
      const follow = 1 - Math.exp(-delta * 4.5);
      nudge.current.x += (pointer.x * hold - nudge.current.x) * follow;
      nudge.current.y += (pointer.y * hold - nudge.current.y) * follow;
    }
    if (turn.current) {
      const ortho = state.camera as THREE.OrthographicCamera;
      const room = (state.size.width / ortho.zoom / 2) * ROOM;
      turn.current.quaternion.setFromAxisAngle(UP, yaw + nudge.current.x * 0.14).multiply(new THREE.Quaternion().setFromAxisAngle(SIDE, nudge.current.y * 0.08));
      // Turned, it is far wider than the logo: it draws back just enough to stay whole in its frame, and comes forward again.
      turn.current.scale.setScalar(softMin(1, room / halfWidth(yaw)));
    }
    if (body.current) {
      body.current.updateWorldMatrix(true, false);
      cut.copy(own).applyMatrix4(body.current.matrixWorld);
    }
    // The page draws a soft shadow under the logo; it goes while the object is turned (app/site.css).
    const shown = Math.round(rest * 50) / 50;
    if (shown !== told.current) {
      told.current = shown;
      gl.domElement.closest<HTMLElement>(".an-object")?.style.setProperty("--object-rest", String(shown));
    }
    // One light goes slowly round in front of the object, so the sheen on the cloth moves while it rests.
    if (sweep.current) {
      const angle = clock.current * 0.35;
      sweep.current.position
        .copy(EYE)
        .multiplyScalar(4.5)
        .addScaledVector(SIDE, Math.cos(angle) * 5)
        .addScaledVector(UP, Math.sin(angle) * 3.5 + 0.5);
    }
  });

  return (
    <>
      <group ref={turn}>
        <group matrix={MIRROR} matrixAutoUpdate={false}>
          <group ref={body} position={[-PIVOT.x, -PIVOT.y, -PIVOT.z]}>
            {carbon ? (
              <>
                <mesh geometry={shape} material={carbon.whole} />
                <mesh geometry={shape} material={carbon.whole} position={[RUN, 0, 0]} quaternion={THIRD} />
                <mesh geometry={shape} material={carbon.whole} position={[RUN, RUN, 0]} quaternion={TWO_THIRDS} />
                {/* the stub that closes the corner; where the cut opens it, its inside is drawn dark and flat, as a cut face */}
                <mesh geometry={shape} material={carbon.stub} position={[RUN, RUN, RUN]}>
                  <mesh geometry={shape} material={stubInside} />
                  <mesh geometry={cap} material={carbon.whole} />
                </mesh>
              </>
            ) : null}
          </group>
        </group>
      </group>
      <pointLight ref={sweep} intensity={16} decay={2} color="#ffffff" />
    </>
  );
}

/** How long a frame may take before the scene is given up for the still picture: the middle one of the first few frames,
 * after the first two, which carry the cost of building the scene. Fifteen frames a second is the floor; under it the
 * page itself stops scrolling smoothly, because the scene and the page share the browser's one thread of frames. */
const WARM_UP = 2, MEASURED = 5, SLOWEST = 1 / 15;

/** Watches the first frames the scene draws and says so, once, if they come too slowly: a machine that draws WebGL without
 * the graphics hardware manages two or three frames a second on this scene (measured in a headless Chromium on 2026-12-13),
 * and the whole page then scrolls at that rate. */
function Pace({ onSlow }: { onSlow?: () => void }) {
  const seen = useRef<number[]>([]);
  const done = useRef(false);
  useFrame((_, delta) => {
    // a frame that comes after the canvas was out of the window says nothing about the machine
    if (done.current || delta > 2) return;
    seen.current.push(delta);
    if (seen.current.length < WARM_UP + MEASURED) return;
    done.current = true;
    const middle = seen.current.slice(WARM_UP).sort((a, b) => a - b)[Math.floor(MEASURED / 2)];
    if (middle > SLOWEST) onSlow?.();
  });
  return null;
}

/** The canvas the triangle is drawn on. It draws only while it is in the window. A browser without WebGL, or one that
 * draws it too slowly to keep the page smooth (`onSlow`), keeps the still picture under it (components/site/hero.tsx). */
export default function Tribar({ live, onReady, onSlow }: { live: TribarLive; onReady?: () => void; onSlow?: () => void }) {
  const [loop, setLoop] = useState<"always" | "never">("always");
  /** The cloth's pictures are here and the object is drawn in them: only then is the scene shown, and its pace watched. */
  const [dressed, setDressed] = useState(false);
  const told = useRef(onReady);
  useEffect(() => {
    told.current = onReady;
  }, [onReady]);
  const onCloth = useMemo(() => () => {
    setDressed(true);
    told.current?.();
  }, []);
  useEffect(() => {
    const watch = window.setInterval(() => setLoop(live.seen ? "always" : "never"), 300);
    return () => window.clearInterval(watch);
  }, [live]);
  return (
    <Canvas
      orthographic
      frameloop={loop}
      dpr={[1, 2]}
      gl={{ antialias: true, alpha: true, powerPreference: "high-performance" }}
      camera={{ position: [40, 40, 40], near: 0.1, far: 200, zoom: 100 }}
      style={{ position: "absolute", inset: 0 }}
      aria-hidden="true"
    >
      <Object3D live={live} onCloth={onCloth} />
      {dressed ? <Pace onSlow={onSlow} /> : null}
    </Canvas>
  );
}
