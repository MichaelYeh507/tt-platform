"use client";

/**
 * Reconstructed 3D ball paths, drawn over the table they were computed against.
 *
 * **Nothing is clipped to the plausible region, and that is the whole design.**
 * Measured 2026-08-14: 22.6 percent of reconstructed points sit below z = 0,
 * beneath the floor the players stand on, and 215 of 242 paths contain at least
 * one. A viewer that dropped those points would draw clean arcs and would be
 * substituting appearance for measurement, which is the failure this project
 * exists to avoid. They are drawn, in a colour that says what they are.
 *
 * The floor plane at z = 0 and the table at z = 0.76 are both rendered, because
 * "below the floor" is only legible if the floor is visible.
 *
 * **The illustrative mode is the one sanctioned departure**, an owner
 * amendment recorded in PROJECT-STATE (2026-08-15) and reshaped twice the
 * same night as each fabrication met the data. Quadratic fits sagged with
 * the broken heights (median z 0.299 m against a 0.76 m table); ballistic
 * heights soared, because 167 bounces over 242 rallies leave a "contact to
 * contact" arc spanning unseen racket hits. What survived is the table
 * plane TRACE: a spline through the cleaned track, claiming no height at
 * all, which is the competitor's own real-data move built on cleaned input
 * instead of deleted input. Off by default, watermarked, dashed in its own
 * colour, measured points kept as dots at their real positions, nothing
 * downstream reads it. The arithmetic lives in `lib/arcFit.ts`.
 *
 * Three.js is y-up and the table frame is z-up, so every position is mapped
 * (x, y, z) to (x, z, y) on the way in. Doing it once here rather than rotating
 * the scene keeps the data in the frame the rest of the codebase uses.
 */

import { useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { Grid, Line, OrbitControls } from "@react-three/drei";
import * as THREE from "three";

import type { BallTrack, Trajectory, TrajectorySet } from "@/lib/api";
import {
  GRAVITY_MPS2,
  applyHomography,
  dropIsolated,
  fitInput,
  smoothTrace,
  splitAtScreenLows,
} from "@/lib/arcFit";
import { insideSpan, type Span } from "@/lib/overlay";
import { splitByFloor, splitIntoArcs, type PathPoint } from "@/lib/trajectory3d";

/** Table frame (x along length, y across width, z up) to three.js (y up). */
function toScene(p: { x: number; y: number; z: number }): [number, number, number] {
  return [p.x, p.z, p.y];
}

/**
 * How much of the path trails the playhead while following a rally, in
 * seconds of footage. A window, not a deletion: the full-match view still
 * draws every point, and scrubbing backwards re-reveals anything the window
 * has passed. Without it the whole rally's path accumulates behind the ball
 * and reads as a string tied to it rather than as flight.
 */
const TRAIL_SECONDS = 2.0;

function Table({ set }: { set: TrajectorySet }) {
  const { table_length_m: L, table_width_m: W, table_height_m: H } = set;
  return (
    <group>
      {/* Playing surface at its real height. */}
      <mesh position={[0, H, 0]} rotation={[-Math.PI / 2, 0, 0]}>
        <planeGeometry args={[L, W]} />
        <meshBasicMaterial color="#1c5cab" transparent opacity={0.35} />
      </mesh>
      {/* White edge line, so the footprint reads even edge on. */}
      <Line
        points={[
          [-L / 2, H, -W / 2], [L / 2, H, -W / 2],
          [L / 2, H, W / 2], [-L / 2, H, W / 2], [-L / 2, H, -W / 2],
        ]}
        color="#e4e4e7"
        lineWidth={1.5}
      />
      {/* Net, 1.83 m wide against a 1.525 m table and 0.1525 m tall. */}
      <mesh position={[0, H + 0.07625, 0]}>
        <boxGeometry args={[0.01, 0.1525, 1.83]} />
        <meshBasicMaterial color="#a1a1aa" transparent opacity={0.5} />
      </mesh>
    </group>
  );
}

/**
 * The table plane trace driven by the 2D detector track, the last-resort
 * mode the owner directed on 2026-08-15: the competitor's pipeline, run on
 * our data with our calibration. Pixels are cleaned of isolated jumps by
 * their verbatim 80 px both-neighbours rule (a deletion, disclosed; the
 * unfiltered detections still draw on the video overlay), projected onto
 * the playing surface through the pipeline's own homography, splined, and
 * drawn at no claimed height. This is the 2D data the video overlay tracks
 * the footage with, which is why it agrees with what the viewer sees in a
 * way nothing derived from the 3D reconstruction did.
 */
/**
 * The decorative arc cap, metres above the table. A hop's arch is the capped
 * ballistic apex for its duration, so short hops stay low and long floats do
 * not soar; the cap is a display constant, not a measurement of anything.
 */
const ARCH_CAP_M = 0.8;

function TableTrace({
  track,
  fps,
  throughFrame,
  traceHeight,
  videoRef,
  spans,
}: {
  track: BallTrack;
  fps: number;
  throughFrame: number;
  traceHeight: number;
  videoRef?: React.RefObject<HTMLVideoElement | null>;
  /** Rally spans for the loaded video. The trace draws only inside one, the
      same gate the 2D overlay holds, because between points the detector
      tracks whatever looks ball-like on a crowd shot and its projection
      through a table homography streaks metres off the court. */
  spans: Span[];
}) {
  // One arched hop per screen-space low, precomputed over the whole window.
  // Each sample carries its frame, so the drawn trail and the riding ball
  // are windows onto one shared fabrication rather than two.
  const hops = useMemo(() => {
    const h = track.homography!;
    const inPlay = track.points.filter(
      (p) => insideSpan(spans, p.frame_idx) !== null,
    );
    const cleaned = dropIsolated(
      inPlay.map((p) => ({ x: p.x_px, y: p.y_px, frame: p.frame_idx })),
    );
    const projected: (PathPoint & { t: number; yPx: number })[] = [];
    for (const p of cleaned) {
      const m = applyHomography(h, p.x, p.y);
      if (!m) continue;
      // A projection far outside the court is a detection near the horizon
      // blowing up through the plane mapping; it cannot be a ball in play.
      if (Math.abs(m.x) > 6 || Math.abs(m.y) > 4) continue;
      projected.push({
        x: m.x,
        y: m.y,
        z: 0,
        frame: p.frame,
        t: p.frame / fps,
        yPx: p.y,
      });
    }

    const out: { frame: number; at: [number, number, number] }[][] = [];
    for (const run of splitIntoArcs(projected, [])) {
      for (const hop of splitAtScreenLows(run)) {
        const smooth = smoothTrace(fitInput(hop), 4);
        if (smooth.length < 2) continue;
        const seconds = (hop[hop.length - 1].t ?? 0) - (hop[0].t ?? 0);
        const apex = Math.min(
          (GRAVITY_MPS2 * seconds * seconds) / 8,
          ARCH_CAP_M,
        );
        const f0 = smooth[0].frame;
        const f1 = smooth[smooth.length - 1].frame;
        out.push(
          smooth.map((s) => {
            const u = f1 > f0 ? (s.frame - f0) / (f1 - f0) : 0;
            return {
              frame: s.frame,
              at: [
                s.x,
                traceHeight + apex * 4 * u * (1 - u),
                s.y,
              ] as [number, number, number],
            };
          }),
        );
      }
    }
    return out;
  }, [track, fps, spans, traceHeight]);

  // Between points there is nothing to say: the trail clears rather than
  // lingering, and it re-forms when the next rally's samples arrive.
  const lines = useMemo(() => {
    if (insideSpan(spans, throughFrame) === null) return [];
    const oldest = throughFrame - TRAIL_SECONDS * fps;
    return hops
      .map((hop) =>
        hop.filter((s) => s.frame <= throughFrame && s.frame >= oldest),
      )
      .filter((hop) => hop.length > 1);
  }, [hops, throughFrame, fps, spans]);

  const ballSamples = useMemo(
    () => hops.flat().sort((a, b) => a.frame - b.frame),
    [hops],
  );

  return (
    <group>
      {lines.map((hop, i) => (
        <Line
          key={i}
          points={hop.map((s) => s.at)}
          color="#a78bfa"
          lineWidth={2}
          dashed
          dashSize={0.06}
          gapSize={0.04}
          transparent
          opacity={0.85}
        />
      ))}
      {videoRef && (
        <SmoothBall
          track={ballSamples}
          videoRef={videoRef}
          fps={fps}
          illustrative
        />
      )}
    </group>
  );
}

/**
 * The detected bounces, drawn on the table surface where the bounce detector
 * placed them.
 *
 * Real data, not fabrication: these are the same `x_m, y_m` placements the
 * analytics heatmap bins, drawn as translucent discs so overlap reads as
 * density. Off table contacts are excluded rather than clamped, the same
 * rule the heatmap holds, because a mark on the table asserts the ball hit
 * the table. While following a rally at a playhead, a bounce appears when
 * the footage reaches it.
 */
function BounceMarks({
  set,
  shown,
  cutAt,
}: {
  set: TrajectorySet;
  shown: Trajectory[];
  cutAt: number | null;
}) {
  const marks = useMemo(() => {
    const halfL = set.table_length_m / 2;
    const halfW = set.table_width_m / 2;
    const out: { x: number; y: number }[] = [];
    for (const trajectory of shown) {
      for (const bounce of trajectory.bounces ?? []) {
        if (bounce.x === null || bounce.y === null) continue;
        if (Math.abs(bounce.x) > halfL || Math.abs(bounce.y) > halfW) continue;
        if (cutAt !== null && bounce.frame > cutAt) continue;
        out.push({ x: bounce.x, y: bounce.y });
      }
    }
    return out;
  }, [shown, cutAt, set.table_length_m, set.table_width_m]);

  return (
    <>
      {marks.map((mark, i) => (
        <group key={i}>
          {/* A soft halo under a bright core, so overlapping contacts sum
              into visible density the way a heatmap reads. */}
          <mesh
            position={[mark.x, set.table_height_m + 0.002, mark.y]}
            rotation={[-Math.PI / 2, 0, 0]}
          >
            <circleGeometry args={[0.11, 24]} />
            <meshBasicMaterial
              color="#22d3ee"
              transparent
              opacity={0.1}
              depthWrite={false}
            />
          </mesh>
          <mesh
            position={[mark.x, set.table_height_m + 0.003, mark.y]}
            rotation={[-Math.PI / 2, 0, 0]}
          >
            <circleGeometry args={[0.035, 24]} />
            <meshBasicMaterial
              color="#22d3ee"
              transparent
              opacity={0.45}
              depthWrite={false}
            />
          </mesh>
        </group>
      ))}
    </>
  );
}

/**
 * Every measured point of the fitted arcs, kept on screen as dots while the
 * illustrative mode draws its curves. This is the mode's honesty floor: the
 * fabricated line may be prettier than the data, but the data never leaves
 * the frame, in the same colours the raw view gives it.
 */
function MeasuredDots({
  dots,
}: {
  dots: { at: [number, number, number]; isBelow: boolean }[];
}) {
  const geometry = useMemo(() => {
    const g = new THREE.BufferGeometry();
    const pos = new Float32Array(dots.length * 3);
    const col = new Float32Array(dots.length * 3);
    const above = new THREE.Color("#3987e5");
    const below = new THREE.Color("#eb6834");
    dots.forEach((d, i) => {
      pos.set(d.at, i * 3);
      const c = d.isBelow ? below : above;
      col.set([c.r, c.g, c.b], i * 3);
    });
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    g.setAttribute("color", new THREE.BufferAttribute(col, 3));
    return g;
  }, [dots]);
  return (
    <points geometry={geometry}>
      <pointsMaterial
        size={0.014}
        vertexColors
        transparent
        opacity={0.38}
        sizeAttenuation
      />
    </points>
  );
}

/**
 * The playhead ball, moved every rendered frame from the video's own clock.
 *
 * This is where the smoothness that React state cannot give lives: the page
 * updates `throughFrame` at about 12 Hz, which reads as stepping, so this
 * mesh reads `video.currentTime` inside the render loop instead, at the
 * display's own rate. **The clock is still the video's**; this is the same
 * honesty rule the cut obeys, sampled more often. A competitor animates its
 * replay ball on `clock.elapsedTime % loop`, a canned cycle that merely
 * resembles playback; scrubbing moves this ball and would not move that one.
 *
 * Two modes, matching the two the scene has. In illustrative mode the ball
 * interpolates along the fitted samples and wears the fit's violet, because
 * a sub frame position on a fabricated curve is itself fabricated. In the
 * measured view it snaps to the latest measured position at or before the
 * playhead and never interpolates, the same refusal the 2D overlay makes;
 * the smoothness there comes from never missing a frame, not from invention.
 * Across a frame gap the ball hides rather than glides.
 */
function SmoothBall({
  track,
  videoRef,
  fps,
  illustrative,
}: {
  track: { frame: number; at: [number, number, number] }[];
  videoRef: React.RefObject<HTMLVideoElement | null>;
  fps: number;
  illustrative: boolean;
}) {
  const mesh = useRef<THREE.Mesh>(null);
  const material = useRef<THREE.MeshBasicMaterial>(null);

  useFrame(() => {
    const video = videoRef.current;
    const m = mesh.current;
    if (!m) return;
    if (!video || track.length === 0) {
      m.visible = false;
      return;
    }
    const f = video.currentTime * fps;
    if (f < track[0].frame - 0.5 || f > track[track.length - 1].frame + 0.5) {
      m.visible = false;
      return;
    }
    // Last sample at or before the playhead, by binary search.
    let lo = 0;
    let hi = track.length - 1;
    while (lo < hi) {
      const mid = (lo + hi + 1) >> 1;
      if (track[mid].frame <= f) lo = mid;
      else hi = mid - 1;
    }
    const a = track[lo];
    const b = lo + 1 < track.length ? track[lo + 1] : null;

    let at: [number, number, number];
    if (!illustrative || !b || b.frame - a.frame > 1.51) {
      // Measured mode, end of track, or a real gap: hold the last measured
      // position while it is fresh, hide once the playhead has left it.
      if (f - a.frame > 1.51) {
        m.visible = false;
        return;
      }
      at = a.at;
    } else if (b.frame - a.frame <= 0) {
      // Chained hops share their junction sample; duplicated frames are a
      // seam, not an interval to divide by.
      at = a.at;
    } else {
      const u = (f - a.frame) / (b.frame - a.frame);
      at = [
        a.at[0] + (b.at[0] - a.at[0]) * u,
        a.at[1] + (b.at[1] - a.at[1]) * u,
        a.at[2] + (b.at[2] - a.at[2]) * u,
      ];
    }
    m.visible = true;
    m.position.set(at[0], at[1], at[2]);
    if (material.current) {
      material.current.color.set(
        illustrative ? "#a78bfa" : at[1] < 0 ? "#eb6834" : "#22d3ee",
      );
    }
  });

  return (
    <mesh ref={mesh} visible={false}>
      <sphereGeometry args={[0.035, 16, 16]} />
      <meshBasicMaterial ref={material} color="#22d3ee" />
    </mesh>
  );
}

/**
 * One path, split at every crossing of z = 0.
 *
 * Drawn as two line sets rather than one gradient so the impossible portion is
 * categorically different rather than a shade. A reader should be able to say
 * which segments are wrong, not sense that some are worse.
 */
function Path({
  trajectory,
  dimmed,
  throughFrame,
  onSelect,
  illustrative = false,
  set,
  videoRef,
  fps,
}: {
  trajectory: Trajectory;
  dimmed: boolean;
  /**
   * Draw quadratic fits instead of the measured polylines. The fits are
   * fabricated for display under the owner amendment in PROJECT-STATE: they
   * render dashed in their own colour, every measured point stays on screen
   * as a dot, and a segment that cannot support a fit falls back to the raw
   * rendering. Nothing outside this component ever sees a fitted value.
   */
  illustrative?: boolean;
  /**
   * Draw only up to this frame, or the whole path when null.
   *
   * This is what makes the scene follow the video instead of showing every
   * reconstructed arc in the match at once, which reads as spaghetti and says
   * nothing about the point being watched.
   *
   * **It is cut, not animated.** The frame comes from the video's own clock, so
   * the head of the line is the position reconstructed for the frame on screen.
   * ProVision's equivalent looks similar and runs on `clock.elapsedTime % loop`,
   * which is a loop that happens to look like play; scrubbing the video moves
   * this and would not move that.
   */
  throughFrame: number | null;
  /** Table geometry: pin height for on table contacts, footprint for the
      on/off table decision. */
  set: TrajectorySet;
  /** The video element whose clock the smooth ball reads. Optional; without
      it the ball falls back to the 12 Hz cut position. */
  videoRef?: React.RefObject<HTMLVideoElement | null>;
  fps?: number;
  onSelect: () => void;
}) {
  const visible = useMemo(() => {
    if (throughFrame === null) return trajectory.points;
    // A point with no frame index cannot be placed on the playhead, so it is
    // held back rather than guessed at either end.
    const upTo = trajectory.points.filter(
      (p) => p.frame !== null && p.frame <= throughFrame,
    );
    if (upTo.length === 0) return upTo;
    // Only the trailing window of footage stays drawn, so the path reads as
    // flight behind the ball rather than a string tied to everywhere it has
    // been. See TRAIL_SECONDS for why this is windowing, not removal.
    const now = upTo[upTo.length - 1].t;
    return upTo.filter((p) => now - p.t <= TRAIL_SECONDS);
  }, [trajectory, throughFrame]);

  /**
   * Arcs between real contacts and across no gaps, then colour runs at floor
   * crossings, then strays.
   *
   * The line breaks at this rally's detected bounces and wherever frames are
   * not adjacent, so a detector jump renders as a stray point rather than a
   * false stroke across the scene, and no stroke draws through a contact as
   * if the ball ignored the table. **Breaking is allowed, removing is not**:
   * a point left alone by the breaks is drawn as a point. The arithmetic and
   * its tests live in `lib/trajectory3d.ts`.
   */
  // The display height of the table-plane trace: just above the surface so
  // it does not z-fight the table. Not a claim about the ball's height; the
  // trace view claims none, which is the whole point of it.
  const traceHeight = set.table_height_m + 0.02;

  const { above, below, strays, fitted, dots, fittedBall } = useMemo(() => {
    const above: [number, number, number][][] = [];
    const below: [number, number, number][][] = [];
    const strays: { at: [number, number, number]; isBelow: boolean }[] = [];
    const fitted: [number, number, number][][] = [];
    const dots: { at: [number, number, number]; isBelow: boolean }[] = [];
    let fittedBall: [number, number, number] | null = null;

    if (illustrative) {
      // The table-plane trace. The measured heights are unusable (median
      // 0.299 m against a 0.76 m table) and the detected contacts are far
      // too sparse to hang physics on (167 bounces over 242 rallies, so a
      // "bounce to bounce" arc spans unseen racket hits and gravity over
      // that span soars metres high; tried live, 2026-08-15). So this view
      // claims no height at all: a spline THROUGH the cleaned track, drawn
      // on the table plane, split only at real frame gaps. It follows the
      // ball as closely as the detector does, which is what makes it track
      // the footage; every measured point still draws as a dot at its real
      // reconstructed position.
      const runs = splitIntoArcs(visible, []);
      for (let i = 0; i < runs.length; i++) {
        const trace = smoothTrace(fitInput(runs[i]), 4);
        if (trace.length > 1) {
          fitted.push(
            trace.map((s): [number, number, number] => [s.x, traceHeight, s.y]),
          );
          if (i === runs.length - 1) {
            const last = trace[trace.length - 1];
            fittedBall = [last.x, traceHeight, last.y];
          }
        } else if (trace.length === 1) {
          strays.push({
            at: [trace[0].x, traceHeight, trace[0].y],
            isBelow: false,
          });
        }
      }
      for (const p of visible) {
        dots.push({ at: toScene(p), isBelow: p.z < 0 });
      }
      return { above, below, strays, fitted, dots, fittedBall };
    }

    const bounces = trajectory.bounce_frames ?? [];
    for (const arc of splitIntoArcs(visible, bounces)) {
      for (const { run, below: isBelow } of splitByFloor(arc)) {
        if (run.length > 1) {
          (isBelow ? below : above).push(run.map(toScene));
        } else if (run.length === 1) {
          strays.push({ at: toScene(run[0]), isBelow });
        }
      }
    }
    return { above, below, strays, fitted, dots, fittedBall };
  }, [visible, trajectory.bounce_frames, illustrative, traceHeight]);

  // The smooth ball's track over the WHOLE trajectory, independent of the
  // 12 Hz cut, so its motion never waits on a React render. Trace samples
  // on the table plane in illustrative mode, the measured points otherwise.
  const ballTrack = useMemo(() => {
    if (!videoRef || throughFrame === null) return null;
    const framed = trajectory.points.filter((p) => p.frame !== null);
    const samples: { frame: number; at: [number, number, number] }[] = [];
    if (illustrative) {
      for (const run of splitIntoArcs(framed, [])) {
        for (const s of smoothTrace(fitInput(run), 4)) {
          samples.push({ frame: s.frame, at: [s.x, traceHeight, s.y] });
        }
      }
    } else {
      for (const p of framed) {
        samples.push({ frame: p.frame!, at: toScene(p) });
      }
    }
    samples.sort((a, b) => a.frame - b.frame);
    return samples;
  }, [videoRef, throughFrame, trajectory, illustrative, traceHeight]);

  const opacity = dimmed ? 0.12 : 0.85;

  return (
    <group onClick={onSelect}>
      {above.map((run, i) => (
        <Line
          key={`a${i}`}
          points={run}
          color="#3987e5"
          lineWidth={dimmed ? 1 : 2}
          transparent
          opacity={opacity}
        />
      ))}
      {below.map((run, i) => (
        <Line
          key={`b${i}`}
          points={run}
          // Amber, the same cue the unvalidated card wears. Not red: this is
          // not an error state, it is a measured property of the method.
          color="#eb6834"
          lineWidth={dimmed ? 1 : 2}
          transparent
          opacity={opacity}
        />
      ))}
      {/* The illustrative fits: dashed and violet, a style nothing measured
          wears, so a screenshot cannot pass one off as the reconstruction
          without also carrying the mark. */}
      {fitted.map((run, i) => (
        <Line
          key={`f${i}`}
          points={run}
          color="#a78bfa"
          lineWidth={dimmed ? 1 : 2}
          dashed
          dashSize={0.06}
          gapSize={0.04}
          transparent
          opacity={opacity}
        />
      ))}
      {!dimmed && dots.length > 0 && <MeasuredDots dots={dots} />}
      {/* Stray points: left alone by the breaks and drawn anyway, because a
          point the detector produced does not vanish just because nothing
          honest connects to it. */}
      {!dimmed &&
        strays.map((stray, i) => (
          <mesh key={`s${i}`} position={stray.at}>
            <sphereGeometry args={[0.015, 8, 8]} />
            <meshBasicMaterial
              color={stray.isBelow ? "#eb6834" : "#3987e5"}
              transparent
              opacity={0.8}
            />
          </mesh>
        ))}
      {/* The ball at the frame on screen, so the eye has something to follow.
          With a video clock available it moves every rendered frame through
          SmoothBall; without one it falls back to the 12 Hz cut position. In
          illustrative mode it wears the fit's colour either way, because a
          smoothly moving ball on a fabricated path is itself fabricated and
          must not wear the measured cyan. */}
      {ballTrack && videoRef && fps ? (
        <SmoothBall
          track={ballTrack}
          videoRef={videoRef}
          fps={fps}
          illustrative={illustrative}
        />
      ) : (
        throughFrame !== null
        && visible.length > 0 && (
          <mesh position={fittedBall ?? toScene(visible[visible.length - 1])}>
            <sphereGeometry args={[0.035, 16, 16]} />
            <meshBasicMaterial
              color={
                fittedBall
                  ? "#a78bfa"
                  : visible[visible.length - 1].z < 0
                    ? "#eb6834"
                    : "#22d3ee"
              }
            />
          </mesh>
        )
      )}
    </group>
  );
}

function Spin() {
  const ref = useRef<THREE.Group>(null);
  useFrame((_, delta) => {
    if (ref.current) ref.current.rotation.y += delta * 0.08;
  });
  return <group ref={ref} />;
}

export function TrajectoryScene({
  set,
  selected,
  onSelect,
  followRallyId = null,
  throughFrame = null,
  illustrative = false,
  videoRef,
  fps,
  track2d = null,
  spans = [],
}: {
  set: TrajectorySet;
  selected: string | null;
  onSelect: (id: string | null) => void;
  /** Illustrative fit mode. Defaults off; the measured view is the view. */
  illustrative?: boolean;
  /** The playing video's element and frame rate, for the smooth ball. */
  videoRef?: React.RefObject<HTMLVideoElement | null>;
  fps?: number;
  /**
   * The 2D track window with its calibration homography. When present and
   * following a rally, the illustrative mode traces IT rather than anything
   * derived from the 3D reconstruction. The page passes null while the
   * on-screen overlay is off, so the trace runs only when the overlay runs.
   */
  track2d?: BallTrack | null;
  /** Rally spans for the loaded video; the trace draws only inside one. */
  spans?: Span[];
  /**
   * Show only the path belonging to this rally, cut at `throughFrame`.
   *
   * Null falls back to drawing every path at once, which is the right view for
   * "what does this whole match look like" and the wrong one for "what just
   * happened". A rally selected on the page picks the second.
   */
  followRallyId?: string | null;
  throughFrame?: number | null;
}) {
  const following = followRallyId
    ? set.trajectories.filter((t) => t.rally_id === followRallyId)
    : null;
  const shown = following && following.length > 0 ? following : set.trajectories;
  const cutAt = following && following.length > 0 ? throughFrame : null;
  // The last-resort mode: following a rally, illustrative on, and the 2D
  // track window carries a calibration. The trace then comes from the same
  // detections the video overlay draws, projected through the pipeline's
  // homography, and the reconstruction-derived paths stay out of the frame.
  const trace2d =
    illustrative && cutAt !== null && fps && track2d?.homography
      ? track2d
      : null;
  return (
    <div className="relative h-[26rem] overflow-hidden rounded-card border border-line bg-fill ">
      {/* The watermark travels with the canvas, not the page chrome, so any
          crop of the scene still says what it is. */}
      {illustrative && (
        <span className="pointer-events-none absolute left-3 top-3 z-10 rounded border border-caution/40 bg-fill/80 px-2 py-1 font-mono text-[10px] uppercase tracking-wider text-caution">
          Illustrative trace · not the measurement
        </span>
      )}
      <Canvas camera={{ position: [3.2, 2.4, 3.2], fov: 45 }} gl={{ alpha: true }}>
        <ambientLight intensity={0.8} />

        {/* The floor at z = 0. Without it, "below the floor" is an assertion
            rather than something a viewer can see. */}
        <Grid
          args={[12, 12]}
          cellSize={0.5}
          cellColor="#2b3038"
          sectionSize={2}
          sectionColor="#3b424d"
          fadeDistance={18}
          position={[0, 0, 0]}
        />

        <Table set={set} />

        <BounceMarks set={set} shown={shown} cutAt={cutAt} />

        {trace2d && cutAt !== null && fps ? (
          <TableTrace
            track={trace2d}
            fps={fps}
            throughFrame={cutAt}
            traceHeight={set.table_height_m + 0.02}
            videoRef={videoRef}
            spans={spans}
          />
        ) : (
          shown.map((trajectory) => (
            <Path
              key={trajectory.id}
              trajectory={trajectory}
              dimmed={selected !== null && selected !== trajectory.id}
              throughFrame={cutAt}
              illustrative={illustrative}
              set={set}
              videoRef={videoRef}
              fps={fps}
              onSelect={() =>
                onSelect(selected === trajectory.id ? null : trajectory.id)
              }
            />
          ))
        )}

        <Spin />
        <OrbitControls
          enablePan={false}
          minDistance={2}
          maxDistance={12}
          target={[0, 0.6, 0]}
        />
      </Canvas>
    </div>
  );
}

export function TrajectoryLegend({
  set,
  focusRallyId = null,
  illustrative = false,
  projected = false,
}: {
  set: TrajectorySet;
  /** When following one rally, report that path's own numbers as well. */
  focusRallyId?: string | null;
  /** Mirrors the scene's mode so the honesty sentence matches what is drawn. */
  illustrative?: boolean;
  /** True when the trace is the projected 2D track rather than 3D-derived. */
  projected?: boolean;
}) {
  const pct = set.n_points
    ? (100 * set.n_below_floor) / set.n_points
    : 0;

  const focused = focusRallyId
    ? set.trajectories.find((t) => t.rally_id === focusRallyId)
    : undefined;

  return (
    <div className="mt-3 space-y-2">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 text-[11px]">
        <span className="inline-flex items-center gap-1.5">
          <span className="h-0.5 w-4 rounded" style={{ background: "#3987e5" }} />
          <span className="text-ink-muted">above the floor</span>
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="h-0.5 w-4 rounded" style={{ background: "#eb6834" }} />
          <span className="text-ink-muted">
            below it, {pct.toFixed(1)} percent of points
          </span>
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span
            className="size-2 rounded-full"
            style={{ background: "#22d3ee", opacity: 0.6 }}
          />
          <span className="text-ink-muted">
            bounce, where the detector placed it
          </span>
        </span>
        <span className="font-mono tabular-nums text-ink-muted">
          {set.n_trajectories_with_sub_floor} of {set.trajectories.length} paths
          affected
        </span>
        {illustrative ? (
          <span className="inline-flex items-center gap-1.5">
            <span
              className="h-0.5 w-4 rounded"
              style={{
                background:
                  "repeating-linear-gradient(90deg, #a78bfa 0 4px, transparent 4px 7px)",
              }}
            />
            <span className="text-caution">
              {projected
                ? "the dashed trace is the detector's own 2D track projected " +
                  "through the pipeline's calibration, cleaned of isolated " +
                  "jumps, splined, and arched per hop with a decorative " +
                  "capped parabola; the arc height measures nothing. It " +
                  "draws only inside rally spans while the overlay is on, " +
                  "the unfiltered detections remain on the video overlay, " +
                  "and nothing downstream reads the trace"
                : "the dashed trace follows the cleaned track on the table " +
                  "plane and claims no height, because the measured heights " +
                  "are unreliable. The measured points stay on screen as " +
                  "faint dots and nothing downstream reads the trace"}
            </span>
          </span>
        ) : (
          <span className="text-ink-faint">
            Lines break at detected bounces and at frame gaps; a point nothing
            honestly connects to stays a point. No point is removed and nothing
            is smoothed.
          </span>
        )}
      </div>

      {/*
        The per path disclosure.

        Watching one rally makes the aggregate figure abstract: a viewer sees an
        arc that does not look like a ball and has no way to tell whether this
        path is one of the bad ones. So the path being followed states its own
        counts. This is not an accuracy figure and needs no ground truth; a point
        under the floor the players stand on is wrong with nothing to compare it
        against, which is why the number was available before anything was
        labeled.
      */}
      {focused && (
        <p className="font-mono text-[11px] tabular-nums text-caution">
          This path: {focused.n_below_floor} of {focused.n_points} points below
          the floor.
        </p>
      )}
    </div>
  );
}
