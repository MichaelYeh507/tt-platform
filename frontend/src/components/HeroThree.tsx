"use client";

/**
 * A code-authored 3D hero: an SLR camera disassembles and reassembles into a
 * table tennis table, then holds a looping rally.
 *
 * **Why a camera.** This product analyses broadcast footage, so a camera
 * becoming the table is the broadcast becoming the analysis. It is the first
 * subject in this thread whose transformation is an argument rather than a
 * trick: the paddle-to-table morph was rejected as awkward because a shape
 * turning into an unrelated shape asks the viewer to accept a non sequitur.
 *
 * **Why procedural rather than a downloaded model.** Every part below is built
 * from primitives in code, so it is authored here. A model from Sketchfab or
 * free3d would carry a per-model licence (CC-BY-NC forbids commercial use, the
 * Sketchfab Standard licence restricts redistribution), would put a third-party
 * asset in a public repo where hard rule 4's amendment covers only what this
 * project created, and if it were the Canon A-1 of the reference image it would
 * carry Canon's trademark regardless of the mesh licence. Procedural sidesteps
 * all three.
 *
 * **Why edges rather than shading.** The reference render is photoreal grey
 * clay on grey, which is the opposite of this site's thin cyan line-art on
 * near-black. Rendering real geometry as glowing edges keeps genuine
 * perspective, depth and occlusion while staying in the language of
 * `home.jpg`, the dashboard, and the SVG hero beside it. Low segment counts are
 * deliberate: faceted reads as technical, smooth reads as a product shot.
 *
 * **The transformation is scale, not topology.** A camera and a table share no
 * mesh topology, so nothing here morphs vertices. Each part keeps its geometry
 * and travels between two transforms, becoming a table part by translating,
 * rotating and scaling non-uniformly. That is why the body can become a table
 * half and a lens ring can become a hinge ring: the box is still a box.
 *
 * **The ball is fabricated and that is deliberate.** Owner's call 2026-08-17: a
 * decorative arc is not a metric, carries no denominator, and no API returns
 * it, so hard rule 2 is not engaged. The line held instead is that it must not
 * impersonate the product's own surfaces, so there are no axes, no readout and
 * no numbers anywhere on this page.
 *
 * Dark only, like the ambient backdrop and the film heroes: the palette is
 * inlined because three cannot read Tailwind's CSS custom properties.
 */

import { useEffect, useMemo, useRef } from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import { Edges } from "@react-three/drei";
import { createTimeline } from "animejs";
import * as THREE from "three";

/** globals.css dark theme, inlined. */
const ACCENT = "#22d3ee";
const SURFACE_1 = "#0e1014";
const INK = "#eef1f6";

const ASSEMBLY_MS = 2600;

/**
 * The mechanical cadence, and the thing this got wrong twice.
 *
 * Both earlier attempts quantised the whole assembly with a stepped ease, on
 * the theory that stepping is what makes motion read as machinery. It is not.
 * A stepped ease just lowers the frame rate: 7 steps across 940 ms in the SVG
 * hero was 7.5 fps, and 18 steps across 3000 ms here was **6 fps**, which is
 * why the owner read both as lag. Choppiness is not mechanism, it is choppiness.
 *
 * Mechanism comes from CHOREOGRAPHY instead. Each part travels smoothly at full
 * frame rate, but it travels FAST and stops HARD (`outExpo`, no overshoot), and
 * the parts are spread out in sequence so the eye reads a machine assembling
 * itself part by part rather than a shape inflating.
 *
 * - `SPREAD` is the fraction of the timeline over which part starts are spread.
 * - `TRAVEL` is how long any one part takes, as a fraction of the timeline.
 *   At 0.3 of 2600 ms that is a ~780 ms move per part.
 *
 * They sum to 1, so the last part lands exactly as the assembly completes.
 */
export const SPREAD = 0.7;
export const TRAVEL = 0.3;

/**
 * The largest delay any part declares. Authored delays are relative to this,
 * then rescaled across SPREAD, so the ordering below can be edited without
 * anyone having to recompute fractions of the timeline.
 */
export const MAX_DELAY = 0.3;

/**
 * The per-part snap. Fast out of the gate, hard settle, no overshoot: overshoot
 * would be more mechanical still, but several parts scale by large factors on
 * the way to becoming table members and an overshoot on those reads as a glitch
 * rather than as a seat.
 */
function outExpo(t: number): number {
  return t >= 1 ? 1 : 1 - Math.pow(2, -10 * t);
}

type Geo =
  | { kind: "box"; args: [number, number, number] }
  | { kind: "cyl"; args: [number, number, number, number] }
  | { kind: "torus"; args: [number, number, number, number] }
  | { kind: "sphere"; args: [number, number, number] };

interface Xform {
  p: [number, number, number];
  r?: [number, number, number];
  s?: [number, number, number];
}

export interface Part {
  name: string;
  geo: Geo;
  /** Where it sits as part of the camera. */
  cam: Xform;
  /** Where it sits as part of the table. */
  tab: Xform;
  /** 0 to MAX_DELAY. Staggering the parts is most of the mechanical read. */
  delay: number;
  /** Accent parts stroke cyan; the rest stroke ink so the frame has hierarchy. */
  ink?: boolean;
}

const HALF_PI = Math.PI / 2;

/**
 * Table dimensions, in the scene's own units. Proportioned off the real thing
 * (2.74 by 1.525 m, 0.76 high) rather than invented, because the silhouette of
 * a table tennis table is recognisable and getting the ratio wrong is the
 * fastest way to make it read as a dining table.
 */
export const T = {
  len: 5.6,
  depth: 3.12,
  top: 0.14,
  legY: -0.78,
  legH: 1.5,
  /**
   * Leg radius. The first pass used 0.13, which is a 0.26 diameter against a
   * 3.12 depth, roughly twice the real ratio, and it made the whole thing read
   * as a dining table rather than a tournament table.
   */
  legR: 0.075,
} as const;

/**
 * Fifteen parts. The mapping is chosen so each destination is plausible for the
 * part that becomes it: the flat body panels become the flat table halves, the
 * cylindrical dials become the cylindrical legs, and the lens's concentric
 * rings become the hinge's concentric rings, which is the move that made this
 * subject worth building.
 */
export const PARTS: Part[] = [
  {
    name: "body",
    geo: { kind: "box", args: [3.4, 2.0, 1.0] },
    cam: { p: [0, 0, 0] },
    tab: {
      p: [-T.len / 4, 0, 0],
      s: [T.len / 2 / 3.4, T.top / 2.0, T.depth / 1.0],
    },
    delay: 0,
  },
  {
    name: "topPlate",
    geo: { kind: "box", args: [3.4, 0.3, 1.0] },
    cam: { p: [0, 1.15, 0] },
    tab: {
      p: [T.len / 4, 0, 0],
      s: [T.len / 2 / 3.4, T.top / 0.3, T.depth / 1.0],
    },
    delay: 0.04,
  },
  {
    name: "backDoor",
    geo: { kind: "box", args: [3.0, 1.7, 0.08] },
    cam: { p: [0, 0, -0.54] },
    // The net: thin across the table's length, standing above the surface.
    tab: {
      p: [0, 0.26, 0],
      s: [0.05 / 3.0, 0.42 / 1.7, (T.depth + 0.3) / 0.08],
    },
    delay: 0.08,
    ink: true,
  },
  {
    name: "prism",
    geo: { kind: "box", args: [1.1, 0.6, 0.9] },
    cam: { p: [0, 1.62, 0] },
    // The net tape along the top.
    tab: {
      p: [0, 0.47, 0],
      s: [0.07 / 1.1, 0.05 / 0.6, (T.depth + 0.36) / 0.9],
    },
    delay: 0.12,
  },
  {
    name: "lensBarrel",
    geo: { kind: "cyl", args: [0.62, 0.62, 1.2, 20] },
    cam: { p: [-0.2, -0.12, 0.92], r: [HALF_PI, 0, 0] },
    // Cylinders default to a Y axis, so zero rotation stands them up as legs.
    tab: {
      p: [-T.len / 2 + 0.5, T.legY, -T.depth / 2 + 0.42],
      r: [0, 0, 0],
      s: [T.legR / 0.62, T.legH / 1.2, T.legR / 0.62],
    },
    delay: 0.16,
    ink: true,
  },
  {
    name: "frontElement",
    geo: { kind: "cyl", args: [0.5, 0.5, 0.07, 20] },
    cam: { p: [-0.2, -0.12, 1.52], r: [HALF_PI, 0, 0] },
    tab: {
      p: [T.len / 2 - 0.5, T.legY, -T.depth / 2 + 0.42],
      r: [0, 0, 0],
      s: [T.legR / 0.5, T.legH / 0.07, T.legR / 0.5],
    },
    delay: 0.18,
    ink: true,
  },
  {
    name: "shutterDial",
    geo: { kind: "cyl", args: [0.28, 0.28, 0.18, 18] },
    cam: { p: [1.18, 1.38, 0] },
    tab: {
      p: [-T.len / 2 + 0.5, T.legY, T.depth / 2 - 0.42],
      s: [T.legR / 0.28, T.legH / 0.18, T.legR / 0.28],
    },
    delay: 0.2,
    ink: true,
  },
  {
    name: "rewindKnob",
    geo: { kind: "cyl", args: [0.24, 0.24, 0.16, 18] },
    cam: { p: [-1.22, 1.36, 0] },
    tab: {
      p: [T.len / 2 - 0.5, T.legY, T.depth / 2 - 0.42],
      s: [T.legR / 0.24, T.legH / 0.16, T.legR / 0.24],
    },
    delay: 0.22,
    ink: true,
  },
  // The three lens rings become concentric collars machined into the centre
  // line, lying FLAT and flush with the surface.
  //
  // The first attempt stood them upright with their axis along the table's
  // length, at radii 0.55 to 1.23 against a top only T.top thick, so the
  // largest spanned roughly y -1.19 to +1.27: it towered over the table and
  // punched through it, and read as a camera lens parked on the net, which is
  // geometrically what it was. A fold hinge is a low-profile pin at the centre
  // line, so these are small, flat, and flush. rotateX of a quarter turn maps
  // the torus's default XY plane onto XZ, putting its axis along Y.
  ...[0.52, 0.9, 1.28].map<Part>((z, i) => ({
    name: `lensRing${i}`,
    geo: { kind: "torus", args: [0.66, 0.05, 6, 20] },
    cam: { p: [-0.2, -0.12, z] },
    tab: {
      p: [0, T.top / 2 + 0.015, 0],
      r: [HALF_PI, 0, 0],
      s: [(0.18 + i * 0.1) / 0.66, (0.18 + i * 0.1) / 0.66, 0.6],
    },
    delay: 0.1 + i * 0.03,
  })),
  // The under-frame: two longitudinal braces and two transverse, a closed
  // rectangle.
  //
  // The first pass had ONE brace down the centre, because the camera has one
  // advance lever and I chose destinations by what the camera happened to offer
  // rather than by what the table needs. That is the same mistake that put
  // collars on two legs of four, and a table with a single bar under it reads as
  // unfinished. An SLR has a bottom plate, an eyepiece and a battery door, so
  // those supply the other three.
  {
    name: "advanceLever",
    geo: { kind: "box", args: [0.52, 0.1, 0.3] },
    cam: { p: [1.52, 1.26, 0.22] },
    tab: {
      p: [0, -1.42, -0.9],
      s: [(T.len - 0.7) / 0.52, 0.07 / 0.1, 0.07 / 0.3],
    },
    delay: 0.24,
    ink: true,
  },
  {
    name: "bottomPlate",
    geo: { kind: "box", args: [3.4, 0.18, 1.0] },
    cam: { p: [0, -1.09, 0] },
    tab: {
      p: [0, -1.42, 0.9],
      s: [(T.len - 0.7) / 3.4, 0.07 / 0.18, 0.07 / 1.0],
    },
    delay: 0.25,
    ink: true,
  },
  {
    name: "eyepiece",
    geo: { kind: "box", args: [0.62, 0.42, 0.16] },
    cam: { p: [0, 1.35, -0.62] },
    tab: {
      p: [-1.9, -1.42, 0],
      s: [0.07 / 0.62, 0.07 / 0.42, (T.depth - 0.9) / 0.16],
    },
    delay: 0.26,
    ink: true,
  },
  {
    name: "batteryDoor",
    geo: { kind: "box", args: [0.7, 0.5, 0.1] },
    cam: { p: [-0.92, -0.86, 0.52] },
    tab: {
      p: [1.9, -1.42, 0],
      s: [0.07 / 0.7, 0.07 / 0.5, (T.depth - 0.9) / 0.1],
    },
    delay: 0.27,
    ink: true,
  },
  // Aprons on BOTH long edges. The grip alone skirted the near edge and left
  // the far one bare, the same failure as the brace above.
  {
    name: "grip",
    geo: { kind: "box", args: [0.46, 1.9, 1.0] },
    cam: { p: [1.62, 0, 0] },
    tab: {
      p: [0, -0.14, T.depth / 2],
      s: [T.len / 0.46, 0.18 / 1.9, 0.07 / 1.0],
    },
    delay: 0.28,
    ink: true,
  },
  {
    name: "hotShoe",
    geo: { kind: "box", args: [0.5, 0.14, 0.5] },
    cam: { p: [0, 1.96, 0] },
    tab: {
      p: [0, -0.14, -T.depth / 2],
      s: [T.len / 0.5, 0.18 / 0.14, 0.07 / 0.5],
    },
    delay: 0.29,
    ink: true,
  },
  // Collars, one per leg.
  //
  // There must be FOUR. The first pass used the camera's two strap lugs and so
  // produced collars on two legs and nothing on the other two, which reads as a
  // bug rather than as detail: a real table's four legs are identical. An SLR
  // has more round parts than its lugs, so the self-timer bezel and the tripod
  // socket supply the other two. They stroke ink rather than accent for the
  // same reason: cyan rings on two of four legs is exactly what made the
  // asymmetry loud.
  ...(
    [
      { p: [-1.78, 0.72, 0], r: [0, HALF_PI, 0] },
      { p: [1.78, 0.72, 0], r: [0, HALF_PI, 0] },
      { p: [1.12, -0.52, 0.52], r: [0, 0, 0] },
      { p: [0.35, -1.04, 0], r: [HALF_PI, 0, 0] },
    ] as { p: [number, number, number]; r: [number, number, number] }[]
  ).map<Part>((from, i) => ({
    name: `collar${i}`,
    geo: { kind: "torus", args: [0.17, 0.04, 6, 12] },
    cam: { p: from.p, r: from.r },
    tab: {
      // Same x/z as the four legs, so each collar seats on one of them.
      p: [
        (i % 2 === 0 ? -1 : 1) * (T.len / 2 - 0.5),
        -0.34,
        (i < 2 ? -1 : 1) * (T.depth / 2 - 0.42),
      ],
      r: [HALF_PI, 0, 0],
      s: [0.115 / 0.17, 0.115 / 0.17, 0.7],
    },
    delay: 0.23 + i * 0.015,
    ink: true,
  })),
  {
    name: "shutterButton",
    geo: { kind: "cyl", args: [0.13, 0.13, 0.1, 12] },
    cam: { p: [0.78, 1.4, 0] },
    // A bolt at the net's base.
    tab: { p: [0, 0.09, 0], s: [0.09 / 0.13, 0.09 / 0.1, 0.09 / 0.13] },
    delay: 0.3,
  },
];

/**
 * The rally, in three arcs with two bounces on opposite sides of the net. A
 * ball that bounces twice on one side reads wrong to anyone who has watched the
 * sport, which is the same constraint the SVG hero's path was built under.
 */
const RALLY_MS = 2800;
const REST_MS = 1400;
const BOUNCE_X = [-1.3, 1.35];

/** Position along the rally, phase 0 to 1. Quadratic arcs, contact at y = top. */
function rallyAt(phase: number): [number, number, number] {
  const surface = T.top / 2 + 0.06;
  const arc = (
    t: number,
    x0: number,
    x1: number,
    peak: number,
    y0: number,
    y1: number,
  ) => {
    const x = x0 + (x1 - x0) * t;
    // A parabola through (0,y0) and (1,y1) with the requested peak height.
    const y = y0 + (y1 - y0) * t + peak * 4 * t * (1 - t);
    return [x, y] as const;
  };
  let x: number;
  let y: number;
  // Entry and exit heights are 1.7 and 1.5, not 2.5 and 2.2. The higher arc flew
  // the ball into the hero's scrim, which is 75 percent opaque at the top to
  // hold the copy's contrast, so the ball rendered grey there whatever colour it
  // was. Keeping the arc inside the clear band is the fix; brightening the ball
  // could not be, because the scrim sits over it.
  if (phase < 0.4) {
    [x, y] = arc(phase / 0.4, -3.9, BOUNCE_X[0], 0.25, 1.7, surface);
  } else if (phase < 0.66) {
    [x, y] = arc(
      (phase - 0.4) / 0.26,
      BOUNCE_X[0],
      BOUNCE_X[1],
      1.05,
      surface,
      surface,
    );
  } else {
    [x, y] = arc((phase - 0.66) / 0.34, BOUNCE_X[1], 4.1, 0.7, surface, 1.5);
  }
  // A little cross-table drift so the arc is not confined to one plane.
  return [x, y, Math.sin(phase * Math.PI) * 0.55 - 0.2];
}

function geometryFor(geo: Geo) {
  switch (geo.kind) {
    case "box":
      return <boxGeometry args={geo.args} />;
    case "cyl":
      return <cylinderGeometry args={geo.args} />;
    case "torus":
      return <torusGeometry args={geo.args} />;
    case "sphere":
      return <sphereGeometry args={geo.args} />;
  }
}

const V = new THREE.Vector3();
const E = new THREE.Euler();

function lerpTo(object: THREE.Object3D, from: Xform, to: Xform, t: number) {
  const fs = from.s ?? [1, 1, 1];
  const ts = to.s ?? [1, 1, 1];
  const fr = from.r ?? [0, 0, 0];
  const tr = to.r ?? [0, 0, 0];
  object.position.set(
    THREE.MathUtils.lerp(from.p[0], to.p[0], t),
    THREE.MathUtils.lerp(from.p[1], to.p[1], t),
    THREE.MathUtils.lerp(from.p[2], to.p[2], t),
  );
  object.rotation.set(
    THREE.MathUtils.lerp(fr[0], tr[0], t),
    THREE.MathUtils.lerp(fr[1], tr[1], t),
    THREE.MathUtils.lerp(fr[2], tr[2], t),
  );
  object.scale.set(
    THREE.MathUtils.lerp(fs[0], ts[0], t),
    THREE.MathUtils.lerp(fs[1], ts[1], t),
    THREE.MathUtils.lerp(fs[2], ts[2], t),
  );
  void V;
  void E;
}

interface Clock {
  /** Assembly progress, 0 camera to 1 table. Driven by anime, read in useFrame. */
  p: number;
  /** Rally phase, 0 to 1, or null while the ball is resting. */
  ball: number | null;
}

function Assembly({ clock }: { clock: React.MutableRefObject<Clock> }) {
  const nodes = useRef<(THREE.Object3D | null)[]>([]);
  const ball = useRef<THREE.Object3D | null>(null);
  const trail = useRef<(THREE.Object3D | null)[]>([]);

  // The per-frame work, as a plain function so it can also be invoked by hand.
  // useFrame does not run in a backgrounded tab, so without this the scene
  // cannot be inspected or captured from a tool at all.
  const paint = () => {
    const p = clock.current.p;
    PARTS.forEach((part, i) => {
      const node = nodes.current[i];
      if (!node) return;
      // Authored delay is 0..MAX_DELAY; rescale it across SPREAD so the whole
      // sequence fits the timeline with TRAVEL left for the last part to move.
      const start = (part.delay / MAX_DELAY) * SPREAD;
      const local = THREE.MathUtils.clamp((p - start) / TRAVEL, 0, 1);
      lerpTo(node, part.cam, part.tab, outExpo(local));
    });

    const phase = clock.current.ball;
    const show = phase !== null && p > 0.98;
    if (ball.current) {
      ball.current.visible = show;
      if (show && phase !== null) {
        const [x, y, z] = rallyAt(phase);
        ball.current.position.set(x, y, z);
      }
    }
    // The trail is a handful of spheres sampled behind the ball. Cheaper than a
    // ribbon and it fades by scale rather than by material, so there is only
    // one material for the whole set.
    trail.current.forEach((node, i) => {
      if (!node) return;
      node.visible = show;
      if (!show || phase === null) return;
      const back = Math.max(0, phase - (i + 1) * 0.022);
      const [x, y, z] = rallyAt(back);
      node.position.set(x, y, z);
      const k = 1 - (i + 1) / (trail.current.length + 1);
      node.scale.setScalar(0.34 * k);
    });
  };

  useFrame(paint);

  useEffect(() => {
    if (process.env.NODE_ENV === "production") return;
    (window as unknown as Record<string, unknown>).__heroThreePaint = paint;
  });

  return (
    <>
      {PARTS.map((part, i) => (
        <mesh
          key={part.name}
          ref={(node) => {
            nodes.current[i] = node;
          }}
        >
          {geometryFor(part.geo)}
          <meshBasicMaterial
            color={SURFACE_1}
            transparent
            opacity={0.34}
            depthWrite={false}
          />
          <Edges
            color={part.ink ? INK : ACCENT}
            threshold={18}
            // The ink parts sit back so the cyan frame reads first.
            {...(part.ink ? { opacity: 0.45, transparent: true } : {})}
          />
        </mesh>
      ))}

      {/* The ball. One opaque white sphere and nothing else.

          It briefly had an additive cyan halo around it, to stand in for the
          glow filter the SVG hero used. That was wrong: this canvas is created
          with `alpha: true`, and additive blending into a transparent
          framebuffer produces alpha the compositor then reads as a murky solid,
          so the "glow" rendered as a dark disc hanging off the table. On a
          transparent canvas the honest way to look bright is to BE bright, so
          the core is pure white at full opacity. */}
      <group
        ref={(node) => {
          ball.current = node;
        }}
        visible={false}
      >
        <mesh>
          <sphereGeometry args={[0.15, 16, 12]} />
          <meshBasicMaterial color="#ffffff" />
        </mesh>
      </group>

      {Array.from({ length: 9 }, (_, i) => (
        <mesh
          key={`trail-${i}`}
          ref={(node) => {
            trail.current[i] = node;
          }}
          visible={false}
        >
          <sphereGeometry args={[0.13, 10, 8]} />
          {/* Near-opaque, normal blending. At 0.42 the trail read grey, because
              an accent at low alpha over a near-black ground converges on the
              ground rather than on the colour. Additive blending was tried and
              rejected for the reason given on the ball above: on an `alpha:
              true` canvas it composites as a murky solid. High opacity is the
              fix that actually works here. */}
          <meshBasicMaterial
            color={ACCENT}
            transparent
            opacity={0.85}
            depthWrite={false}
          />
        </mesh>
      ))}
    </>
  );
}

/**
 * A slow continuous orbit. Two sines at incommensurate rates, so the camera
 * never lands in a pattern the eye can lock onto and there is no loop point,
 * which is the whole reason this hero exists instead of a video.
 */
/**
 * Dev-only handle on the r3f state.
 *
 * r3f only draws inside requestAnimationFrame, and rAF does not fire in a
 * backgrounded tab, so a scene being driven from a tool cannot be seen at all
 * without a way to force a frame. This exposes the renderer, scene and camera
 * so a single `gl.render(scene, camera)` can be issued by hand. Costs nothing
 * in production because the whole block is stripped.
 */
function DevHandle() {
  const state = useThree();
  useEffect(() => {
    if (process.env.NODE_ENV === "production") return;
    const w = window as unknown as Record<string, unknown>;
    w.__heroThreeGl = {
      gl: state.gl,
      scene: state.scene,
      camera: state.camera,
      setSize: (width: number, height: number) => {
        state.gl.setSize(width, height, false);
        const cam = state.camera as THREE.PerspectiveCamera;
        cam.aspect = width / height;
        cam.updateProjectionMatrix();
      },
    };
  }, [state]);
  return null;
}

/**
 * The net's mesh, as one line set.
 *
 * This is the one piece of geometry that is NOT a transformed camera part, and
 * that is deliberate rather than an oversight: a net's mesh has no counterpart
 * on a camera, and inventing one would repeat the mistake that put a lens
 * barrel on the net and collars on half the legs. It appears only once the
 * plates are seated, so nothing about the assembly implies it folded out of
 * anything.
 *
 * The net used to be a 0.05-thin plate and nothing else, which from a camera
 * this close to edge-on was very nearly invisible. One `lineSegments` is one
 * draw call for 29 lines, which is why it is a buffer rather than 29 meshes.
 */
function NetMesh({ clock }: { clock: React.MutableRefObject<Clock> }) {
  const ref = useRef<THREE.LineSegments | null>(null);

  const geometry = useMemo(() => {
    const halfZ = (T.depth + 0.3) / 2;
    const yBottom = T.top / 2;
    const yTop = 0.47;
    const points: number[] = [];
    const columns = 26;
    for (let i = 0; i <= columns; i++) {
      const z = -halfZ + (2 * halfZ * i) / columns;
      points.push(0, yBottom, z, 0, yTop, z);
    }
    for (let row = 1; row < 3; row++) {
      const y = yBottom + ((yTop - yBottom) * row) / 3;
      points.push(0, y, -halfZ, 0, y, halfZ);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute("position", new THREE.Float32BufferAttribute(points, 3));
    return geo;
  }, []);

  useFrame(() => {
    const node = ref.current;
    if (!node) return;
    const k = THREE.MathUtils.clamp((clock.current.p - 0.9) / 0.1, 0, 1);
    node.visible = k > 0;
    // 0.32 was still too faint to read at hero scale. A real net IS small
    // relative to the table (15.25 cm of net on a 152.5 cm depth, a tenth), so
    // the answer is to make it brighter rather than taller.
    (node.material as THREE.LineBasicMaterial).opacity = 0.6 * k;
  });

  return (
    <lineSegments ref={ref} geometry={geometry} visible={false}>
      <lineBasicMaterial color={INK} transparent opacity={0} />
    </lineSegments>
  );
}

function Rig() {
  const { camera } = useThree();
  useFrame((state) => {
    const t = state.clock.elapsedTime;
    camera.position.set(
      Math.sin(t * 0.11) * 2.6,
      3.0 + Math.sin(t * 0.077) * 0.4,
      8.6 + Math.cos(t * 0.09) * 0.5,
    );
    camera.lookAt(0, 0.15, 0);
  });
  return null;
}

export function HeroThree({ children }: { children: React.ReactNode }) {
  const clock = useRef<Clock>({ p: 0, ball: null });

  // Reduced motion lands on the finished table with no assembly and no rally.
  // The end state IS the still, so there is no poster to keep in sync, which is
  // the trap the video heroes carry.
  const reduced = useMemo(
    () =>
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches,
    [],
  );

  useEffect(() => {
    if (reduced) {
      clock.current.p = 1;
      clock.current.ball = null;
      return;
    }

    // anime drives two plain objects and r3f reads them in useFrame. Going
    // through anime rather than hand-rolling the timing keeps the stepped ease,
    // which is what reads as mechanical; going through a ref rather than React
    // state keeps it off the render path.
    // Linear here on purpose. The global clock must advance evenly so the
    // per-part `outExpo` snaps are what the eye reads; easing the clock as well
    // would smear every part's timing and easing it in STEPS is what made this
    // read as lag.
    const assembly = createTimeline().add(
      clock.current,
      { p: [0, 1], duration: ASSEMBLY_MS, ease: "linear" },
      0,
    );

    const rally = createTimeline({ loop: true, autoplay: false }).add(
      clock.current,
      {
        ball: [
          { to: 0, duration: 0 },
          { to: 1, duration: RALLY_MS, ease: "linear" },
          { to: 1, duration: REST_MS },
        ],
      },
      0,
    );

    assembly.then(() => rally.play());

    if (process.env.NODE_ENV !== "production") {
      (window as unknown as Record<string, unknown>).__heroThree = {
        assembly,
        rally,
        clock,
        parts: PARTS.length,
      };
    }

    return () => {
      assembly.pause();
      rally.pause();
      assembly.revert();
      rally.revert();
    };
  }, [reduced]);

  return (
    <section className="relative flex min-h-[85vh] w-full items-start justify-center overflow-hidden">
      {/* The floor's pool of light, in CSS rather than in the scene: a ground
          plane would need lighting, and everything here is unlit basic
          material on purpose. */}
      <div
        aria-hidden
        className="absolute inset-0"
        style={{
          background:
            "radial-gradient(60rem 32rem at 50% 68%, rgb(34 211 238 / 0.13), rgb(34 211 238 / 0.04) 45%, transparent 70%)",
        }}
      />

      <div aria-hidden className="absolute inset-0">
        <Canvas
          gl={{ antialias: true, alpha: true }}
          dpr={[1, 2]}
          camera={{ position: [0, 3, 8.6], fov: 38 }}
        >
          <DevHandle />
          <Rig />
          <Assembly clock={clock} />
          <NetMesh clock={clock} />
        </Canvas>
      </div>

      {/* A scrim so the copy holds contrast, fading to the page ground at the
          bottom so the hero hands over rather than stopping. */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-gradient-to-b from-surface-0/75 via-transparent to-surface-0"
      />

      <div className="relative z-10 w-full">{children}</div>
    </section>
  );
}
