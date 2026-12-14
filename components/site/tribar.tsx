"use client";

import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { clockAfter, TURN, turnsAt } from "@/lib/site-graphics";
import { weave, WEAVE_TOWS } from "@/lib/site-media";

/* The logo's triangle as an object (ADR-0228 amendments 1 to 4). The mark is a Penrose triangle: three square beams that
 * each meet the next at a right angle and still close into a triangle, which no solid can do. It can be built honestly,
 * though, and looked at from the one direction where it closes: along the diagonal of the three beams' axes. So:
 *
 *   beam X runs along x, beam Y along y from X's far end, beam Z along z from Y's far end. Z's far end is then nearer the
 *   eye than X's near end by exactly a multiple of the view's direction (1, 1, 1), and covers it.
 *
 * What makes the fake corner read as the other two is one more piece at Z's far end: the first stretch of beam X again,
 * moved toward the eye, and cut by a plane that holds the view's direction (x - y = W), so the cut is seen edge-on and the
 * piece runs into the real beam X behind it without a seam.
 *
 * The object is one rigid thing, and it turns only about the line it is looked along (amendment 4): flat to the screen,
 * like a wheel, so it is the closed triangle at every moment and never comes apart. A third of the way round lays each
 * beam where the next one was, which is the logo again. At the hero it does not turn: it stands as the logo, and a nudge
 * of the pointer tips it a little, which is the one time it is seen from anywhere else. Once the page has gone on to the
 * next section it turns a third, rests, and turns again.
 *
 * It is woven carbon, made to look like the real thing (amendment 3): a 2x2 twill under a coat of clear resin, lit by a
 * photographer's soft boxes. The cloth is three pictures of one surface (scripts/site-weave.py); the fibers are a metal
 * that draws the light out across themselves, so the two families of tows take the light differently and trade places as
 * the object turns under the lights. The cloth is laid as on one moulded part (amendment 4): it runs through every joint
 * without a break, and its tows line up across every edge. */

const W = 1; // a beam's side
/** The triangle's side, corner to corner. A whole number of beam sides, so that from one corner to the next is a whole
 * number of the cloth's pictures (RUN * TOWS / WEAVE_TOWS = 6): the cloth then meets itself at every joint, the fake one
 * included, and across every edge. */
const L = 5;
const RUN = L - W; // from one corner to the next
/** Tows across a beam's side: the cloth's scale. Eight repeats of the twill, which repeats every four tows: fine enough
 * to read as cloth on a moulded part and not as a pattern, and still tows on a laptop's screen. */
const TOWS = 32;
/** The rounding of a beam's edges, as a share of its side: a moulded part's radius, and what catches the light along
 * every edge. */
const EDGE = 0.05;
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
 * end), whether the page has gone on past the hero, and whether to draw at all. */
export type TribarLive = {
  progress: number;
  /** The page has gone on to the section after the hero: the object turns only then. */
  engaged: boolean;
  seen: boolean;
  /** Where the pointer is over the window, from -1 to 1 each way, and when it last moved (ms, performance.now()). A nudge
   * of the pointer tips the object a little while it rests; left alone it settles back into the logo. */
  pointer?: { x: number; y: number; at: number };
};

const clamp = (x: number) => Math.min(1, Math.max(0, x));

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
  { at: [-0.47, -0.82, 0.33], inner: 10, outer: 50, power: 0.1 }, // the floor's own light: tows along y
  // between those three, for the tows as the object turns: less of each, so the light still falls from up and left
  { at: [0.47, 0.82, 0.33], inner: 6, outer: 38, power: 0.3 },
  { at: [-0.94, 0, 0.33], inner: 6, outer: 38, power: 0.26 },
  { at: [0.47, -0.82, 0.33], inner: 8, outer: 40, power: 0.1 },
  { at: [0.36, 0.9, -0.25], inner: 3, outer: 17, power: 3.6 }, // rim, mirrored by the coat of the faces that look up
  { at: [-0.9, 0.2, -0.38], inner: 3, outer: 15, power: 2.2 }, // rim, mirrored by the coat of the faces that look left
  { at: [-0.47, 0.82, -0.33], inner: 3, outer: 18, power: 1.6 }, // rim between those two, for a face on its way past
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
  const width = 512, height = 256;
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
      color: "#4f5257",
      map: cloth.tone,
      metalness: 1,
      roughness: 0.44,
      normalMap: cloth.normal,
      normalScale: new THREE.Vector2(0.9, 0.9),
      anisotropy: 0.8,
      anisotropyMap: cloth.grain,
      clearcoat: 1,
      clearcoatRoughness: 0.1,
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

/** A beam's shape, in the beam's own frame: it runs along x from 0, and is W by W across.
 *
 * The cloth is laid by where a point is in the object, not by which beam it is on: a face that looks along z takes its
 * cloth by (x, y), one that looks along x by (y, z), one along y by (z, x). Two faces in one plane then carry one cloth
 * straight through the joint between them, and across an edge the same tows go on (the two sides are each other's
 * mirror in the edge, as a cloth folded there). Beams Y and Z are this shape turned so that x goes to y, y to z and z to
 * x, which is the same order, and every beam starts a whole number of the cloth's pictures from the last, so one shape
 * serves all of them. */
function beamShape(length: number) {
  const shape = new RoundedBoxGeometry(length, W, W, 5, EDGE);
  shape.translate(length / 2, W / 2, W / 2);
  const position = shape.attributes.position, uv = shape.attributes.uv;
  const perFace = position.count / 6;
  for (let index = 0; index < position.count; index += 1) {
    const x = position.getX(index), y = position.getY(index), z = position.getZ(index);
    const face = Math.floor(index / perFace); // the two faces across x, then the two across y, then the two across z
    if (face < 2) uv.setXY(index, y, z);
    else if (face < 4) uv.setXY(index, z, x);
    else uv.setXY(index, x, y);
  }
  uv.needsUpdate = true;
  return shape;
}

function Object3D({ live, onCloth }: { live: TribarLive; onCloth?: () => void }) {
  const turn = useRef<THREE.Group>(null);
  const body = useRef<THREE.Group>(null);
  const sweep = useRef<THREE.PointLight>(null);
  /** The object's own time, which runs only while it turns (lib/site-graphics.ts), and the light's, which always runs. */
  const clock = useRef(0);
  const lit = useRef(0);
  const was = useRef(false);
  const nudge = useRef({ x: 0, y: 0 });
  /* The stub's cut: the plane x - y = W in the object's own frame, kept in the world's frame every frame. It holds the
   * direction the object is seen along, so it is edge-on however far round the object is. */
  const cut = useMemo(() => new THREE.Plane(), []);
  const own = useMemo(() => new THREE.Plane(new THREE.Vector3(-1, 1, 0).normalize(), W / Math.SQRT2), []);
  const cloth = useCloth();
  const carbon = useCarbon(cloth, cut);
  /* Every beam runs on through the corner at its far end, into the beam that leaves it. The two share that corner's
   * faces exactly, cloth and all, so the eye finds no line where one beam stops and the next starts. */
  const shape = useMemo(() => beamShape(L), []);
  /* Tipped by the pointer, the cut is no longer edge-on. Its inside is drawn dark and flat, and the face it leaves on
   * the stub is closed with the same cloth: a rectangle, a beam's side one way and its diagonal the other. */
  const stubInside = useMemo(() => new THREE.MeshBasicMaterial({ color: "#0b0c0e", side: THREE.BackSide, clippingPlanes: [cut] }), [cut]);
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
    // The triangle is about 5 units wide and 4.3 tall on the screen at rest, and no corner of it is ever more than 2.63
    // from its middle: room for it at every angle of its turn, and a margin.
    const ortho = camera as THREE.OrthographicCamera;
    ortho.zoom = Math.min(size.width / 6.1, size.height / 5.7);
    ortho.updateProjectionMatrix();
    invalidate();
  }, [camera, size, gl, invalidate]);

  useFrame((_, delta) => {
    const still = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const step = Math.min(delta, 0.1);
    const engaged = !still && live.engaged;
    clock.current = clockAfter(clock.current, step, engaged, was.current);
    was.current = engaged;
    if (!still) lit.current += step;
    const turns = still ? 0 : turnsAt(clock.current);
    // How nearly the object is the logo just now: 1 at rest, 0 once it has turned a little.
    const rest = 1 - clamp(Math.abs(turns - Math.round(turns)) / 0.04);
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
      // Its turn is about the line it is seen along and nothing else: clockwise, a third of the way round to a turn.
      // The nudge tips it after that, about the screen's upright and its level.
      turn.current.quaternion
        .setFromAxisAngle(UP, nudge.current.x * 0.14)
        .multiply(new THREE.Quaternion().setFromAxisAngle(SIDE, nudge.current.y * 0.08))
        .multiply(new THREE.Quaternion().setFromAxisAngle(EYE, -turns * TURN));
    }
    if (body.current) {
      body.current.updateWorldMatrix(true, false);
      cut.copy(own).applyMatrix4(body.current.matrixWorld);
    }
    // One light goes slowly round in front of the object, so the sheen on the cloth moves while it rests.
    if (sweep.current) {
      const angle = lit.current * 0.35;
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
                {/* the stub that closes the corner: beam X again, nearer the eye, as far as the cut */}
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
