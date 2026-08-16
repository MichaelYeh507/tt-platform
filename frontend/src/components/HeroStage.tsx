"use client";

/**
 * The homepage hero as a stage that answers the pointer.
 *
 * For a hover-capable, motion-tolerant viewer the ground is
 * `hero-orbit.mp4`, a generated orbital arc around the arena encoded
 * all-intra so any frame is one seek away: pointer X drives
 * `video.currentTime` through a spring, so moving the mouse IS moving the
 * camera. Everyone else, touch and reduced motion alike, keeps the
 * original ambient loop untouched. Provenance for both files is in
 * PROJECT-STATE; they are authored product assets under amended hard
 * rule 4.
 *
 * Above the ground, the title plate (children) drifts gently with the
 * pointer and a spotlight sweeps the floor between them, as if the venue
 * lighting noticed the visitor. Springs on transform, opacity and the
 * scrub head only; motion carries no information, and the resting state is
 * exactly the old static hero.
 *
 * The videos are decorative (aria-hidden, muted, no controls) and dark
 * theme only, like the ambient backdrop: the light theme keeps the plain
 * ground rather than a dark video slab.
 */

import { useEffect, useRef, useState } from "react";
import {
  motion,
  useMotionTemplate,
  useMotionValue,
  useSpring,
} from "framer-motion";

const STAGE_DRIFT_Y = 10; // px the arena drifts vertically against the pointer
const PLATE_DRIFT = 7; // px the title plate moves with the pointer
// The scrub never lands exactly on the last frame: some decoders show the
// first frame again past the end, which reads as the camera snapping home.
const SCRUB_END_MARGIN_S = 0.08;
// The generated arc is not compositionally symmetric: its first second and
// a half hold the table well left of frame. The rest point is the frame
// where the table sits centred under the spotlight, picked by eye from the
// shot's own frames (3.2 s of 5.04), and the pointer reaches an equal time
// span either side so left and right feel the same. The lopsided head of
// the shot is simply never shown.
const SCRUB_CENTER_FRACTION = 3.2 / 5.04;
const SCRUB_HALF_SPAN_FRACTION = 1.7 / 5.04;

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
  const rawStageY = useMotionValue(0);
  const rawPlateX = useMotionValue(0);
  const rawPlateY = useMotionValue(0);
  const rawSpotX = useMotionValue(50);
  const rawSpotY = useMotionValue(35);
  const rawSpotAlpha = useMotionValue(0);
  const stageY = useSpring(rawStageY, spring);
  const plateX = useSpring(rawPlateX, spring);
  const plateY = useSpring(rawPlateY, spring);
  const spotX = useSpring(rawSpotX, { stiffness: 70, damping: 24 });
  const spotY = useSpring(rawSpotY, { stiffness: 70, damping: 24 });
  const spotAlpha = useSpring(rawSpotAlpha, { stiffness: 80, damping: 26 });

  // The scrub head, normalised 0..1 across the orbit. Softer spring than
  // the drifts: the camera should swing like a jib, not flick.
  const scrubVideo = useRef<HTMLVideoElement | null>(null);
  const rawScrub = useMotionValue(0.5);
  const scrub = useSpring(rawScrub, { stiffness: 46, damping: 20 });

  useEffect(() => {
    if (still) return;
    const apply = (value: number) => {
      const element = scrubVideo.current;
      if (!element || !element.duration) return;
      const centered =
        SCRUB_CENTER_FRACTION + (value - 0.5) * 2 * SCRUB_HALF_SPAN_FRACTION;
      const target = Math.min(
        element.duration - SCRUB_END_MARGIN_S,
        Math.max(0, centered * element.duration),
      );
      if (Math.abs(element.currentTime - target) > 0.02) {
        element.currentTime = target;
      }
    };
    // Land the resting frame once metadata arrives, so the first paint is
    // the centre of the arc rather than frame zero at the arc's edge.
    const element = scrubVideo.current;
    const center = () => apply(scrub.get());
    element?.addEventListener("loadedmetadata", center);
    const unsubscribe = scrub.on("change", apply);
    return () => {
      element?.removeEventListener("loadedmetadata", center);
      unsubscribe();
    };
  }, [still, scrub]);

  const spotlight = useMotionTemplate`radial-gradient(42rem circle at ${spotX}% ${spotY}%, rgb(34 211 238 / 0.10), rgb(255 255 255 / 0.03) 40%, transparent 65%)`;

  const onPointerMove = (event: React.PointerEvent<HTMLElement>) => {
    if (still || !frame.current) return;
    const rect = frame.current.getBoundingClientRect();
    const px = (event.clientX - rect.left) / rect.width - 0.5;
    const py = (event.clientY - rect.top) / rect.height - 0.5;
    rawScrub.set(px + 0.5);
    rawStageY.set(-py * STAGE_DRIFT_Y);
    rawPlateX.set(px * PLATE_DRIFT);
    rawPlateY.set(py * PLATE_DRIFT);
    rawSpotX.set((px + 0.5) * 100);
    rawSpotY.set((py + 0.5) * 100);
    rawSpotAlpha.set(1);
  };

  const onPointerLeave = () => {
    rawScrub.set(0.5);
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
      {/* The arena, oversized so its vertical drift never exposes an edge.
          Two grounds, one mounted: the pointer-scrubbed orbit for viewers
          who can drive it, the ambient loop for everyone else. */}
      <motion.div
        aria-hidden
        style={{ y: stageY, scale: 1.05 }}
        className="absolute inset-0 hidden dark:block"
      >
        {/* Keyed per branch: both are <video> in the same slot, and without
            keys React reuses the DOM node while only swapping the <source>
            child, which a media element ignores after its initial load. */}
        {still ? (
          <video
            key="ambient-loop"
            className="size-full object-cover"
            autoPlay
            muted
            loop
            playsInline
            poster="/ambient-arena.webp"
          >
            <source src="/hero-loop.mp4" type="video/mp4" />
          </video>
        ) : (
          <video
            key="orbit-scrub"
            ref={scrubVideo}
            className="size-full object-cover"
            muted
            playsInline
            preload="auto"
          >
            <source src="/hero-orbit.mp4" type="video/mp4" />
          </video>
        )}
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
