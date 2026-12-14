"use client";

import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Environment, Lightformer } from "@react-three/drei";
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import { turnsAt } from "@/lib/site-graphics";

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
 * Each beam is woven carbon: a 2x2 twill, drawn once (weavePictures), its tows running along and across the beam under a
 * clear coat. Beams Y and Z are beam X turned by a third and two thirds of a turn about the view's direction, so the
 * picture has the triangle's own three-fold symmetry. */

const W = 1; // a beam's side
const L = 5.1; // the triangle's side, corner to corner
const RUN = L - W; // a beam's own length: the corner belongs to the beam that leaves it
/** Tows across a beam's side: the cloth's scale. Three repeats of the twill, which repeats every four tows. */
const TOWS = 12;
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

/** Woven carbon, drawn once: a 2x2 twill, twelve tows each way. Three pictures of the same cloth: its tone (every tow a
 * bundle of fine fibers, darker where it dives under the next), its relief (a tow is a flattened rope, high along its
 * middle), and the direction its fibers run at each point, which is what makes the light break one way on the tows that
 * run along the beam and the other way on those that cross it (the material's anisotropy map: red and green hold the
 * direction, blue how strongly). */
function weavePictures() {
  const size = 512;
  const cell = size / TOWS;
  const make = () => {
    const canvas = document.createElement("canvas");
    canvas.width = canvas.height = size;
    return canvas;
  };
  const tone = make(), relief = make(), grain = make();
  const pens = [tone, relief, grain].map((canvas) => canvas.getContext("2d"));
  if (pens.some((pen) => !pen)) return { tone, relief, grain };
  const [tonePen, reliefPen, grainPen] = pens as CanvasRenderingContext2D[];
  const toneData = tonePen.createImageData(size, size), reliefData = reliefPen.createImageData(size, size), grainData = grainPen.createImageData(size, size);
  // A small fixed generator, so every visit draws the same cloth: one number for a tow, one for a fiber in it.
  const chance = (a: number, b: number) => {
    const x = Math.sin(a * 127.1 + b * 311.7) * 43758.5453;
    return x - Math.floor(x);
  };
  for (let y = 0; y < size; y += 1) {
    for (let x = 0; x < size; x += 1) {
      const i = Math.floor(x / cell), j = Math.floor(y / cell);
      const fx = x / cell - i - 0.5, fy = y / cell - j - 0.5;
      const step = (((i - j) % 4) + 4) % 4;
      // Over two, under two, one tow on at each row: steps 0 and 1 show the tow that runs down the picture, 2 and 3 the
      // one that runs across it.
      const down = step < 2;
      const across = down ? fx : fy; // from the tow's middle, -0.5 to 0.5
      const along = down ? ((1 - step) + fy + 0.5) / 2 : ((step - 2) + fx + 0.5) / 2; // through the stretch that shows, 0 to 1
      const tow = down ? i : TOWS + j;
      const crown = Math.sqrt(Math.max(0, 1 - 3.6 * across * across));
      const lift = Math.pow(Math.sin(Math.PI * along), 0.4);
      const height = crown * (0.42 + 0.58 * lift);
      const fiber = chance(tow + 1, Math.floor((across + 0.5) * 22));
      const edge = Math.min(1, (0.5 - Math.abs(across)) / 0.09);
      const end = Math.min(1, Math.min(along, 1 - along) / 0.07);
      // The tows that run down the picture are drawn lighter than those that cross it, as the eye sees a twill: two
      // tones in a diagonal step. The light then moves that difference about (the grain, below).
      const shade = (down ? 1 : 0.58) * (0.7 + 0.3 * height) * (0.74 + 0.26 * fiber) * (0.93 + 0.07 * chance(tow, 7)) * (0.42 + 0.58 * edge) * (0.5 + 0.5 * end);
      const at = (y * size + x) * 4;
      const grey = Math.round(255 * Math.min(1, shade));
      toneData.data[at] = toneData.data[at + 1] = toneData.data[at + 2] = grey;
      toneData.data[at + 3] = 255;
      const high = Math.round(255 * height * (0.9 + 0.1 * fiber));
      reliefData.data[at] = reliefData.data[at + 1] = reliefData.data[at + 2] = high;
      reliefData.data[at + 3] = 255;
      // The light is drawn out across the fibers, so the direction kept is the one across the tow.
      grainData.data[at] = down ? 255 : 128;
      grainData.data[at + 1] = down ? 128 : 255;
      grainData.data[at + 2] = 255;
      grainData.data[at + 3] = 255;
    }
  }
  tonePen.putImageData(toneData, 0, 0);
  reliefPen.putImageData(reliefData, 0, 0);
  grainPen.putImageData(grainData, 0, 0);
  return { tone, relief, grain };
}

/** The one light that moves is a point of light, so its sheen falls off across a face. For it alone every surface is taken
 * to lie in the plane of the screen through the object's middle: then the stub at the fake corner, which is nearer the eye
 * than the beam it runs into, is lit exactly as that beam is, and the corner stays closed. */
const FLAT_TO_LIGHT = (shader: { fragmentShader: string }) => {
  shader.fragmentShader = shader.fragmentShader.replace(
    "#include <lights_fragment_begin>",
    THREE.ShaderChunk.lights_fragment_begin.replace("vec3 geometryPosition = - vViewPosition;", "vec3 geometryPosition = vec3( - vViewPosition.xy, -40.0 );"),
  );
};

/** The cloth as a material, and the same again cut by the stub's plane. */
function useCarbon(cut: THREE.Plane) {
  return useMemo(() => {
    const pictures = weavePictures();
    const cloth = (picture: HTMLCanvasElement, colour: boolean) => {
      const texture = new THREE.CanvasTexture(picture);
      texture.wrapS = texture.wrapT = THREE.RepeatWrapping;
      texture.anisotropy = 8;
      texture.colorSpace = colour ? THREE.SRGBColorSpace : THREE.NoColorSpace;
      return texture;
    };
    const whole = new THREE.MeshPhysicalMaterial({
      color: "#565a62",
      map: cloth(pictures.tone, true),
      bumpMap: cloth(pictures.relief, false),
      bumpScale: 0.3,
      metalness: 0,
      ior: 1.9,
      roughness: 0.48,
      anisotropy: 0.5,
      anisotropyMap: cloth(pictures.grain, false),
      clearcoat: 0.35,
      clearcoatRoughness: 0.2,
      envMapIntensity: 1,
    });
    whole.onBeforeCompile = FLAT_TO_LIGHT;
    const stub = whole.clone();
    stub.onBeforeCompile = FLAT_TO_LIGHT;
    stub.clippingPlanes = [cut];
    return { whole, stub };
  }, [cut]);
}

/** A beam's shape, in the beam's own frame: it runs along x from 0, and is W by W across. The cloth is laid flat on each
 * of its faces at the same scale, its tows along and across the beam, a whole number of them to a side. */
function beamShape(length: number) {
  const shape = new RoundedBoxGeometry(length, W, W, 3, 0.028);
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

function Object3D({ live }: { live: TribarLive }) {
  const turn = useRef<THREE.Group>(null);
  const body = useRef<THREE.Group>(null);
  const sweep = useRef<THREE.PointLight>(null);
  const clock = useRef(0);
  const nudge = useRef({ x: 0, y: 0 });
  const told = useRef(-1);
  /* The stub's cut: the plane x - y = W in the object's own frame, kept in the world's frame every frame. */
  const cut = useMemo(() => new THREE.Plane(), []);
  const own = useMemo(() => new THREE.Plane(new THREE.Vector3(-1, 1, 0).normalize(), W / Math.SQRT2), []);
  const carbon = useCarbon(cut);
  const shape = useMemo(() => beamShape(RUN), []);
  const stubInside = useMemo(() => new THREE.MeshBasicMaterial({ color: "#1c1e22", side: THREE.BackSide, clippingPlanes: [cut] }), [cut]);
  const { camera, size, gl, invalidate } = useThree();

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
            <mesh geometry={shape} material={carbon.whole} />
            <mesh geometry={shape} material={carbon.whole} position={[RUN, 0, 0]} quaternion={THIRD} />
            <mesh geometry={shape} material={carbon.whole} position={[RUN, RUN, 0]} quaternion={TWO_THIRDS} />
            {/* the stub that closes the corner; where the cut opens it, its inside is drawn dark and flat, as a cut face */}
            <mesh geometry={shape} material={carbon.stub} position={[RUN, RUN, RUN]}>
              <mesh geometry={shape} material={stubInside} />
            </mesh>
          </group>
        </group>
      </group>
      <pointLight ref={sweep} intensity={16} decay={2} color="#ffffff" />
      <Environment resolution={256}>
        <color attach="background" args={["#474a52"]} />
        {/* Each of the three kinds of face the eye sees mirrors one part of the room: the faces that look left, the faces
            that look up and to the right, the faces that look down and to the right. A light in each part, of its own
            strength, gives the three their three tones: light, middle and dark, as a drawing of a solid would. */}
        <Lightformer form="rect" intensity={1.3} color="#ffffff" position={[-8.6, 1.7, 1.7]} scale={[13, 13, 1]} onUpdate={(self) => self.lookAt(0, 0, 0)} />
        <Lightformer form="rect" intensity={0.8} color="#eef1f6" position={[1.7, 1.7, -8.6]} scale={[13, 13, 1]} onUpdate={(self) => self.lookAt(0, 0, 0)} />
        <Lightformer form="rect" intensity={0.34} color="#d1d5db" position={[1.7, -8.6, 1.7]} scale={[13, 13, 1]} onUpdate={(self) => self.lookAt(0, 0, 0)} />
      </Environment>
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
      onCreated={() => onReady?.()}
      style={{ position: "absolute", inset: 0 }}
      aria-hidden="true"
    >
      <Object3D live={live} />
      <Pace onSlow={onSlow} />
    </Canvas>
  );
}
