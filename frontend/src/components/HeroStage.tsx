"use client";

/**
 * The homepage hero as a stage that answers the pointer.
 *
 * Three layers at three depths: the arena loop drifts against the pointer,
 * the title plate (children) drifts with it, and a spotlight sweeps the
 * floor between them, as if the venue lighting noticed the visitor. Springs
 * on transform and opacity only; motion carries no information, and the
 * resting state is exactly the old static hero.
 *
 * The video is decorative (aria-hidden, muted, no controls) and its poster
 * is the committed arena still, so nothing here depends on the loop
 * existing. Dark theme only, like the ambient backdrop: the light theme
 * keeps the plain ground rather than a dark video slab.
 *
 * Disengaged under prefers-reduced-motion and on coarse pointers, where a
 * drag would fight the scroll.
 */

import { useEffect, useRef, useState } from "react";
import {
  motion,
  useMotionTemplate,
  useMotionValue,
  useSpring,
} from "framer-motion";

const STAGE_DRIFT = 14; // px the arena moves against the pointer
const PLATE_DRIFT = 7; // px the title plate moves with it

export function HeroStage({ children }: { children: React.ReactNode }) {
  const frame = useRef<HTMLElement | null>(null);
  const [still, setStill] = useState(true);

  useEffect(() => {
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)");
    const fine = window.matchMedia("(hover: hover) and (pointer: fine)");
    const apply = () => setStill(reduced.matches || !fine.matches);
    apply();
    reduced.addEventListener("change", apply);
    fine.addEventListener("change", apply);
    return () => {
      reduced.removeEventListener("change", apply);
      fine.removeEventListener("change", apply);
    };
  }, []);

  // Sources are set by the pointer; the springs follow the sources. Setting
  // a spring directly is ambiguous across framer versions, and this page
  // proved it: the followers ignored direct sets that the player card's
  // version of the pattern happened to accept.
  const spring = { stiffness: 90, damping: 22 };
  const rawStageX = useMotionValue(0);
  const rawStageY = useMotionValue(0);
  const rawPlateX = useMotionValue(0);
  const rawPlateY = useMotionValue(0);
  const rawSpotX = useMotionValue(50);
  const rawSpotY = useMotionValue(35);
  const rawSpotAlpha = useMotionValue(0);
  const stageX = useSpring(rawStageX, spring);
  const stageY = useSpring(rawStageY, spring);
  const plateX = useSpring(rawPlateX, spring);
  const plateY = useSpring(rawPlateY, spring);
  const spotX = useSpring(rawSpotX, { stiffness: 70, damping: 24 });
  const spotY = useSpring(rawSpotY, { stiffness: 70, damping: 24 });
  const spotAlpha = useSpring(rawSpotAlpha, { stiffness: 80, damping: 26 });

  const spotlight = useMotionTemplate`radial-gradient(42rem circle at ${spotX}% ${spotY}%, rgb(34 211 238 / 0.10), rgb(255 255 255 / 0.03) 40%, transparent 65%)`;

  const onPointerMove = (event: React.PointerEvent<HTMLElement>) => {
    if (still || !frame.current) return;
    const rect = frame.current.getBoundingClientRect();
    const px = (event.clientX - rect.left) / rect.width - 0.5;
    const py = (event.clientY - rect.top) / rect.height - 0.5;
    rawStageX.set(-px * STAGE_DRIFT);
    rawStageY.set(-py * STAGE_DRIFT);
    rawPlateX.set(px * PLATE_DRIFT);
    rawPlateY.set(py * PLATE_DRIFT);
    rawSpotX.set((px + 0.5) * 100);
    rawSpotY.set((py + 0.5) * 100);
    rawSpotAlpha.set(1);
  };

  const onPointerLeave = () => {
    rawStageX.set(0);
    rawStageY.set(0);
    rawPlateX.set(0);
    rawPlateY.set(0);
    rawSpotAlpha.set(0);
  };

  return (
    <section
      ref={frame}
      onPointerMove={onPointerMove}
      onPointerLeave={onPointerLeave}
      className="relative flex min-h-[85vh] w-full items-start justify-center overflow-hidden"
    >
      {/* The arena, oversized so its drift never exposes an edge. */}
      <motion.div
        aria-hidden
        style={{ x: stageX, y: stageY, scale: 1.05 }}
        className="absolute inset-0 hidden dark:block"
      >
        <video
          className="size-full object-cover"
          autoPlay
          muted
          loop
          playsInline
          poster="/ambient-arena.webp"
        >
          <source src="/hero-loop.mp4" type="video/mp4" />
        </video>
      </motion.div>

      {/* A light scrim, fixed to the viewport rather than the drifting
          stage: just enough for the copy up top, and the bottom fades to the
          page ground so the hero hands over rather than ending. */}
      <div
        aria-hidden
        className="absolute inset-0 hidden bg-gradient-to-b from-black/45 via-transparent to-surface-0 dark:block"
      />

      {/* The pointer's spotlight, between the stage and the plate. */}
      <motion.div
        aria-hidden
        style={{ background: spotlight, opacity: spotAlpha }}
        className="pointer-events-none absolute inset-0 hidden mix-blend-screen dark:block"
      />

      <motion.div
        style={{ x: plateX, y: plateY }}
        className="relative z-10 w-full"
      >
        {children}
      </motion.div>
    </section>
  );
}
