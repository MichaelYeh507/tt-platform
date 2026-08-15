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
  onSelect,
}: {
  trajectory: Trajectory;
  dimmed: boolean;
  onSelect: () => void;
}) {
  const { above, below } = useMemo(() => {
    const above: [number, number, number][][] = [];
    const below: [number, number, number][][] = [];
    let run: [number, number, number][] = [];
    let runBelow: boolean | null = null;

    for (const point of trajectory.points) {
      const isBelow = point.z < 0;
      if (runBelow === null) runBelow = isBelow;
      if (isBelow !== runBelow) {
        // Close the run and start the next one from the same point, so the two
        // colours meet rather than leaving a gap at the crossing.
        if (run.length > 1) (runBelow ? below : above).push(run);
        run = run.length ? [run[run.length - 1]] : [];
        runBelow = isBelow;
      }
      run.push(toScene(point));
    }
    if (run.length > 1) (runBelow ? below : above).push(run);
    return { above, below };
  }, [trajectory]);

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
}: {
  set: TrajectorySet;
  selected: string | null;
  onSelect: (id: string | null) => void;
}) {
  return (
    <div className="h-[26rem] overflow-hidden rounded-xl border border-zinc-200 bg-zinc-50 dark:border-zinc-800 dark:bg-zinc-900">
      <Canvas camera={{ position: [3.2, 2.4, 3.2], fov: 45 }}>
        <color attach="background" args={["#fafafa"]} />
        <ambientLight intensity={0.8} />

        {/* The floor at z = 0. Without it, "below the floor" is an assertion
            rather than something a viewer can see. */}
        <Grid
          args={[12, 12]}
          cellSize={0.5}
          cellColor="#d4d4d8"
          sectionSize={2}
          sectionColor="#a1a1aa"
          fadeDistance={18}
          position={[0, 0, 0]}
        />

        <Table set={set} />

        {set.trajectories.map((trajectory) => (
          <Path
            key={trajectory.id}
            trajectory={trajectory}
            dimmed={selected !== null && selected !== trajectory.id}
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

export function TrajectoryLegend({ set }: { set: TrajectorySet }) {
  const pct = set.n_points
    ? (100 * set.n_below_floor) / set.n_points
    : 0;

  return (
    <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-[11px]">
      <span className="inline-flex items-center gap-1.5">
        <span className="h-0.5 w-4 rounded" style={{ background: "#3987e5" }} />
        <span className="text-zinc-500">above the floor</span>
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="h-0.5 w-4 rounded" style={{ background: "#eb6834" }} />
        <span className="text-zinc-500">
          below it, {pct.toFixed(1)} percent of points
        </span>
      </span>
      <span className="font-mono tabular-nums text-zinc-500">
        {set.n_trajectories_with_sub_floor} of {set.trajectories.length} paths
        affected
      </span>
    </div>
  );
}
