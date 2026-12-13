"use client";

import { useEffect, useLayoutEffect, useMemo, useRef, useState, type RefObject } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Environment, Lightformer } from "@react-three/drei";
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";

/* The logo's triangle as an object (ADR-0228 amendment 1). The mark is a Penrose triangle: three square beams that each
 * meet the next at a right angle and still close into a triangle, which no solid can do. It can be built honestly, though,
 * and looked at from the one direction where it closes: along the diagonal of the three beams' axes. So:
 *
 *   beam X runs along x, beam Y along y from X's far end, beam Z along z from Y's far end. Z's far end is then nearer the
 *   eye than X's near end by exactly a multiple of the view's direction (1, 1, 1), and covers it.
 *
 * What makes the fake corner read as the other two is one more piece at Z's far end: the first stretch of beam X again,
 * moved toward the eye, and cut by a plane that holds the view's direction (x - y = W), so the cut is seen edge-on and the
 * piece runs into the real beam X behind it without a seam. Turned away from that one direction the object is three beams
 * and a stub, which is the point: what it is depends on the direction it is seen from, and that is the company's name.
 *
 * Each beam is a laminate: N plies, stacked across the beam, each with its own fiber direction, which the light shows as
 * the direction of its streak (the material's anisotropy). Beams Y and Z are beam X turned by a third and two thirds of a
 * turn about the view's direction, so the picture has the triangle's own three-fold symmetry. */

const W = 1; // a beam's side
const L = 5.1; // the triangle's side, corner to corner
const N = 6; // plies in a beam
const T = W / N; // a ply's thickness
const RUN = L - W; // a beam's own length: the corner belongs to the beam that leaves it
/** How far apart two plies stand once the laminate has parted. */
const GAP = 0.12;
/** Where the object ends once the page has scrolled through its stage: turned about the screen's upright and tipped, and a
 * little smaller, so all three beams stay in the picture. */
const END = { yaw: 0.5, pitch: -0.25, scale: 0.86 };
/** The plies' fiber angles, from a beam's inside face to its outside face, in degrees. */
const LAYUP = [0, 45, 90, -45, 45, 0] as const;
/** The view's direction, from the object to the eye, and the screen's up for it: with this up, beam X lies level. */
const EYE = new THREE.Vector3(1, 1, 1).normalize();
const UP = new THREE.Vector3(0, 1, -1).normalize();
const SIDE = new THREE.Vector3().crossVectors(UP, EYE).normalize();
/** A third of a turn about the view's direction takes x to y, y to z and z to x. */
const THIRD = new THREE.Quaternion().setFromAxisAngle(EYE, (2 * Math.PI) / 3);
const TWO_THIRDS = new THREE.Quaternion().setFromAxisAngle(EYE, (4 * Math.PI) / 3);
/** The point the object turns about: the triangle's middle on the screen, at the beams' mean depth. */
const PIVOT = new THREE.Vector3((5 * L) / 6 - W / 3, L / 2, L / 6 + W / 3);

/** What the page tells the object, read every frame: how far the visitor is through the stage (0 at the hero, 1 at its
 * end), and whether to draw at all. */
export type TribarLive = {
  progress: number;
  seen: boolean;
  /** Where the pointer is over the window, from -1 to 1 each way, and when it last moved (ms, performance.now()). A nudge
   * of the pointer turns the object a little, enough to open its corner; left alone it settles back into the logo. */
  pointer?: { x: number; y: number; at: number };
  /** For trying poses: the turn the object ends on, in place of the page's own. */
  pose?: { yaw: number; pitch: number; gap?: number; scale?: number };
};

const ease = (x: number) => {
  const t = Math.min(1, Math.max(0, x));
  return t * t * (3 - 2 * t);
};
const span = (x: number, from: number, to: number) => ease((x - from) / (to - from));

/** One tone per ply of the layup: carbon is never one black. */
const TONES = ["#1d1f24", "#24262c", "#1f2126", "#282a30", "#212328", "#1a1c20"];

/** Unidirectional carbon, drawn once: tows side by side along the picture's width, each a little lighter or darker than its
 * neighbour, and fine fibers along them. It is both the plies' tone and their relief, so the light breaks along the fiber. */
function fiberPicture() {
  const size = 256;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = size;
  const pen = canvas.getContext("2d");
  if (!pen) return canvas;
  // A small fixed generator, so every visit draws the same carbon.
  let seed = 7;
  const rand = () => ((seed = (seed * 16807) % 2147483647) - 1) / 2147483646;
  pen.fillStyle = "#d0d0d0";
  pen.fillRect(0, 0, size, size);
  const tows = 6;
  for (let tow = 0; tow < tows; tow += 1) {
    const top = (tow * size) / tows;
    const tone = 196 + Math.round(rand() * 44);
    pen.fillStyle = `rgb(${tone},${tone},${tone})`;
    pen.fillRect(0, top, size, size / tows);
    // the valley between two tows
    pen.fillStyle = "rgba(0,0,0,0.28)";
    pen.fillRect(0, top, size, 2);
  }
  for (let fiber = 0; fiber < 260; fiber += 1) {
    const y = rand() * size;
    const light = rand() > 0.5;
    pen.fillStyle = light ? `rgba(255,255,255,${0.04 + rand() * 0.1})` : `rgba(0,0,0,${0.03 + rand() * 0.09})`;
    pen.fillRect(0, y, size, 1 + rand() * 2.4);
  }
  return canvas;
}

function usePlyMaterials(clip?: THREE.Plane) {
  return useMemo(() => {
    const picture = fiberPicture();
    return LAYUP.map((angle, index) => {
      const fibers = new THREE.CanvasTexture(picture);
      fibers.wrapS = fibers.wrapT = THREE.RepeatWrapping;
      fibers.anisotropy = 8;
      fibers.center.set(0.5, 0.5);
      fibers.rotation = (angle * Math.PI) / 180;
      fibers.repeat.set(RUN / W, 1);
      fibers.colorSpace = THREE.SRGBColorSpace;
      const relief = fibers.clone();
      relief.colorSpace = THREE.NoColorSpace;
      const material = new THREE.MeshPhysicalMaterial({
        color: TONES[index],
        map: fibers,
        bumpMap: relief,
        bumpScale: 0.35,
        metalness: 0.2,
        ior: 2.2,
        roughness: 0.44,
        clearcoat: 0.45,
        clearcoatRoughness: 0.28,
        anisotropy: 0.6,
        anisotropyRotation: (angle * Math.PI) / 180,
        envMapIntensity: 1,
      });
      material.onBeforeCompile = FLAT_TO_LIGHT;
      if (clip) material.clippingPlanes = [clip];
      return material;
    });
  }, [clip]);
}

/** A beam's plies, in the beam's own frame: it runs along x from 0, its plies are stacked along y and it is W deep in z.
 * `length` is how far it runs; `spread` (a ref's number, 0 to 1) parts the plies along the stack. */
function Plies({ length, materials, spread, inside }: { length: number; materials: THREE.Material[]; spread: RefObject<number>; inside?: THREE.Material }) {
  const geometry = useMemo(() => new RoundedBoxGeometry(length, T, W, 3, 0.022), [length]);
  const group = useRef<THREE.Group>(null);
  useFrame(() => {
    const plies = group.current?.children;
    if (!plies) return;
    const open = spread.current ?? 0;
    for (let index = 0; index < plies.length; index += 1) plies[index].position.y = (index + 0.5) * T + (index - (N - 1) / 2) * GAP * open;
  });
  return (
    <group ref={group}>
      {materials.map((material, index) => (
        <mesh key={index} geometry={geometry} material={material} position={[length / 2, (index + 0.5) * T, W / 2]}>
          {/* where a cut opens a ply, its inside is drawn dark and flat, as a cut face */}
          {inside ? <mesh geometry={geometry} material={inside} /> : null}
        </mesh>
      ))}
    </group>
  );
}

/** The logo's triangle turns the other way round from the one built above (each of its beams owns the corner it leaves going
 * clockwise). A mirror in the plane that holds the view's direction and the screen's upright mirrors the picture left to
 * right and nothing else: v - 2 (v . s) s, with s the screen's level. */
const MIRROR = new THREE.Matrix4().set(-1 / 3, 2 / 3, 2 / 3, 0, 2 / 3, 2 / 3, -1 / 3, 0, 2 / 3, -1 / 3, 2 / 3, 0, 0, 0, 0, 1);

/** The one light that moves is a point of light, so its sheen falls off across a face. For it alone every surface is taken
 * to lie in the plane of the screen through the object's middle: then the stub at the fake corner, which is nearer the eye
 * than the beam it runs into, is lit exactly as that beam is, and the corner stays closed. */
const FLAT_TO_LIGHT = (shader: { fragmentShader: string }) => {
  shader.fragmentShader = shader.fragmentShader.replace(
    "#include <lights_fragment_begin>",
    THREE.ShaderChunk.lights_fragment_begin.replace("vec3 geometryPosition = - vViewPosition;", "vec3 geometryPosition = vec3( - vViewPosition.xy, -40.0 );"),
  );
};

function Object3D({ live }: { live: TribarLive }) {
  const turn = useRef<THREE.Group>(null);
  const body = useRef<THREE.Group>(null);
  const sweep = useRef<THREE.PointLight>(null);
  const stub = useRef<THREE.Group>(null);
  const spread = useRef(0);
  const clock = useRef(0);
  const nudge = useRef({ x: 0, y: 0 });
  /* The stub's cut: the plane x - y = W in the object's own frame, kept in the world's frame every frame. */
  const cut = useMemo(() => new THREE.Plane(), []);
  const own = useMemo(() => new THREE.Plane(new THREE.Vector3(-1, 1, 0).normalize(), W / Math.SQRT2), []);
  const materials = usePlyMaterials();
  const stubMaterials = usePlyMaterials(cut);
  const stubInside = useMemo(() => new THREE.MeshBasicMaterial({ color: "#101114", side: THREE.BackSide, clippingPlanes: [cut] }), [cut]);
  const { camera, size, gl, invalidate } = useThree();

  useLayoutEffect(() => {
    gl.localClippingEnabled = true;
    camera.up.copy(UP);
    camera.position.copy(EYE).multiplyScalar(40);
    camera.lookAt(0, 0, 0);
    // The triangle is about 5.3 units wide and 4.7 tall on the screen, and it turns: room for both.
    const ortho = camera as THREE.OrthographicCamera;
    ortho.zoom = Math.min(size.width / 6.1, size.height / 5.7);
    ortho.updateProjectionMatrix();
    invalidate();
  }, [camera, size, gl, invalidate]);

  useFrame((state, delta) => {
    const still = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const p = still ? 0 : live.progress;
    // Through the hero the triangle holds; then it turns about the screen's upright and gives itself away; then its
    // plies part.
    const away = span(p, 0.06, 0.6);
    const part = span(p, 0.5, 0.96);
    // The pointer's nudge: followed while the pointer moves, let go of a little after it stops.
    const pointer = live.pointer;
    if (pointer && !still) {
      const idle = (performance.now() - pointer.at) / 1000;
      const hold = idle < 0.7 ? 1 : Math.exp(-(idle - 0.7) * 2.4);
      const follow = 1 - Math.exp(-delta * 4.5);
      nudge.current.x += (pointer.x * hold - nudge.current.x) * follow;
      nudge.current.y += (pointer.y * hold - nudge.current.y) * follow;
    }
    if (turn.current) {
      const yaw = (live.pose?.yaw ?? END.yaw) * away + nudge.current.x * 0.16 * (1 - away);
      const pitch = (live.pose?.pitch ?? END.pitch) * away + nudge.current.y * 0.1 * (1 - away);
      turn.current.quaternion.setFromAxisAngle(UP, yaw).multiply(new THREE.Quaternion().setFromAxisAngle(SIDE, pitch));
      turn.current.scale.setScalar(1 - (1 - (live.pose?.scale ?? END.scale)) * away);
    }
    spread.current = part;
    // The stub is only there to close the corner. Once the object has turned far enough to show that, it draws back into
    // the beam it stands on, so what parts afterwards is three beams and nothing else.
    if (stub.current) stub.current.scale.setScalar(1 - span(away, 0.04, 0.5));
    if (body.current) {
      body.current.updateWorldMatrix(true, false);
      cut.copy(own).applyMatrix4(body.current.matrixWorld);
    }
    // One light goes slowly round in front of the object, so the sheen on every ply moves, and no two plies alike.
    if (!still) clock.current += delta;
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
            <Plies length={RUN} materials={materials} spread={spread} />
            <group position={[RUN, 0, 0]} quaternion={THIRD}>
              <Plies length={RUN} materials={materials} spread={spread} />
            </group>
            <group position={[RUN, RUN, 0]} quaternion={TWO_THIRDS}>
              <Plies length={RUN} materials={materials} spread={spread} />
            </group>
            <group ref={stub} position={[RUN, RUN, RUN]}>
              <Plies length={RUN} materials={stubMaterials} spread={spread} inside={stubInside} />
            </group>
          </group>
        </group>
      </group>
      <pointLight ref={sweep} intensity={34} decay={2} color="#ffffff" />
      <Environment resolution={256}>
        <color attach="background" args={["#1b1d21"]} />
        {/* Each of the three kinds of face the eye sees mirrors one part of the room: the faces that look left, the faces
            that look up and to the right, the faces that look down and to the right. A light in each part, of its own
            strength, gives the three their three tones: light, middle and dark, as a drawing of a solid would. */}
        <Lightformer form="rect" intensity={5.2} color="#ffffff" position={[-8.6, 1.7, 1.7]} scale={[13, 13, 1]} onUpdate={(self) => self.lookAt(0, 0, 0)} />
        <Lightformer form="rect" intensity={2.1} color="#eef1f6" position={[1.7, 1.7, -8.6]} scale={[13, 13, 1]} onUpdate={(self) => self.lookAt(0, 0, 0)} />
        <Lightformer form="rect" intensity={0.5} color="#d1d5db" position={[1.7, -8.6, 1.7]} scale={[13, 13, 1]} onUpdate={(self) => self.lookAt(0, 0, 0)} />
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
