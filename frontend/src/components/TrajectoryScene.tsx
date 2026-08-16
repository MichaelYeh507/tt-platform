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
 * Three.js is y-up and the table frame is z-up, so every position is mapped
 * (x, y, z) to (x, z, y) on the way in. Doing it once here rather than rotating
 * the scene keeps the data in the frame the rest of the codebase uses.
 */

import { useMemo, useRef, useState } from "react";
import { Canvas, useFrame } from "@react-three/fiber";
import { Grid, Line, OrbitControls } from "@react-three/drei";
import * as THREE from "three";

import type { Trajectory, TrajectorySet } from "@/lib/api";
import { splitByFloor, splitIntoArcs } from "@/lib/trajectory3d";

/** Table frame (x along length, y across width, z up) to three.js (y up). */
function toScene(p: { x: number; y: number; z: number }): [number, number, number] {
  return [p.x, p.z, p.y];
}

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
}: {
  trajectory: Trajectory;
  dimmed: boolean;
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
  onSelect: () => void;
}) {
  const visible = useMemo(() => {
    if (throughFrame === null) return trajectory.points;
    // A point with no frame index cannot be placed on the playhead, so it is
    // held back rather than guessed at either end.
    return trajectory.points.filter(
      (p) => p.frame !== null && p.frame <= throughFrame,
    );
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
  const { above, below, strays } = useMemo(() => {
    const above: [number, number, number][][] = [];
    const below: [number, number, number][][] = [];
    const strays: { at: [number, number, number]; isBelow: boolean }[] = [];

    for (const arc of splitIntoArcs(visible, trajectory.bounce_frames ?? [])) {
      for (const { run, below: isBelow } of splitByFloor(arc)) {
        if (run.length > 1) {
          (isBelow ? below : above).push(run.map(toScene));
        } else if (run.length === 1) {
          strays.push({ at: toScene(run[0]), isBelow });
        }
      }
    }
    return { above, below, strays };
  }, [visible, trajectory.bounce_frames]);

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
          Only while the path is being cut at a playhead. */}
      {throughFrame !== null && visible.length > 0 && (
        <mesh position={toScene(visible[visible.length - 1])}>
          <sphereGeometry args={[0.035, 16, 16]} />
          <meshBasicMaterial
            color={visible[visible.length - 1].z < 0 ? "#eb6834" : "#22d3ee"}
          />
        </mesh>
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
}: {
  set: TrajectorySet;
  selected: string | null;
  onSelect: (id: string | null) => void;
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
  return (
    <div className="h-[26rem] overflow-hidden rounded-card border border-line bg-fill ">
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

        {shown.map((trajectory) => (
          <Path
            key={trajectory.id}
            trajectory={trajectory}
            dimmed={selected !== null && selected !== trajectory.id}
            throughFrame={cutAt}
            onSelect={() =>
              onSelect(selected === trajectory.id ? null : trajectory.id)
            }
          />
        ))}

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
}: {
  set: TrajectorySet;
  /** When following one rally, report that path's own numbers as well. */
  focusRallyId?: string | null;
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
        <span className="font-mono tabular-nums text-ink-muted">
          {set.n_trajectories_with_sub_floor} of {set.trajectories.length} paths
          affected
        </span>
        <span className="text-ink-faint">
          Lines break at detected bounces and at frame gaps; a point nothing
          honestly connects to stays a point. No point is removed and nothing
          is smoothed.
        </span>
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
