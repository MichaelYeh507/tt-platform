"use client";

/**
 * The player hero portrait as a broadcast trading card: the panel tilts
 * toward the pointer, a specular sheen sweeps the surface, and the cutout
 * shifts against its ground for depth. Pure presentation, springs on
 * transform and opacity only, and every value it reacts to is the pointer:
 * motion never carries information here, it is material.
 *
 * The image stays the hotlinked citation, untouched: the tilt, sheen and
 * glow are the compositor's, the same line the .cul-portrait grade walks.
 *
 * Reduced motion: the pointer handlers disengage entirely and the card
 * renders at rest, which is already the correct static state.
 */

import { useEffect, useRef, useState } from "react";
import { motion, useMotionValue, useSpring, useMotionTemplate } from "framer-motion";

import type { Player } from "@/lib/api";

const TILT_X = 9; // degrees at the vertical extremes
const TILT_Y = 12; // degrees at the horizontal extremes
const PARALLAX = 10; // px of counter-shift on the cutout

export function PlayerHeroCard({ player }: { player: Player }) {
  const frame = useRef<HTMLDivElement | null>(null);
  const [still, setStill] = useState(true);

  // Engaged only after mount and only when the viewer allows motion, so the
  // server render and the reduced-motion render are the same resting card.
  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const apply = () => setStill(query.matches);
    apply();
    query.addEventListener("change", apply);
    return () => query.removeEventListener("change", apply);
  }, []);

  // Sources set by the pointer, springs following the sources. Setting a
  // spring directly is version-ambiguous in framer; HeroStage found that out
  // the hard way, so both components drive the sources.
  const rawRotateX = useMotionValue(0);
  const rawRotateY = useMotionValue(0);
  const rawShiftX = useMotionValue(0);
  const rawShiftY = useMotionValue(0);
  const rawSheenX = useMotionValue(50);
  const rawSheenY = useMotionValue(30);
  const rawSheenAlpha = useMotionValue(0);
  const rotateX = useSpring(rawRotateX, { stiffness: 180, damping: 18 });
  const rotateY = useSpring(rawRotateY, { stiffness: 180, damping: 18 });
  const shiftX = useSpring(rawShiftX, { stiffness: 160, damping: 20 });
  const shiftY = useSpring(rawShiftY, { stiffness: 160, damping: 20 });
  const sheenX = useSpring(rawSheenX, { stiffness: 120, damping: 20 });
  const sheenY = useSpring(rawSheenY, { stiffness: 120, damping: 20 });
  const sheenAlpha = useSpring(rawSheenAlpha, { stiffness: 120, damping: 22 });

  const sheen = useMotionTemplate`radial-gradient(34rem circle at ${sheenX}% ${sheenY}%, rgb(255 255 255 / 0.14), rgb(34 211 238 / 0.05) 35%, transparent 60%)`;

  const onPointerMove = (event: React.PointerEvent<HTMLDivElement>) => {
    if (still || !frame.current) return;
    const rect = frame.current.getBoundingClientRect();
    const px = (event.clientX - rect.left) / rect.width - 0.5;
    const py = (event.clientY - rect.top) / rect.height - 0.5;
    rawRotateY.set(px * TILT_Y);
    rawRotateX.set(-py * TILT_X);
    rawShiftX.set(-px * PARALLAX);
    rawShiftY.set(-py * PARALLAX);
    rawSheenX.set((px + 0.5) * 100);
    rawSheenY.set((py + 0.5) * 100);
    rawSheenAlpha.set(1);
  };

  const onPointerLeave = () => {
    rawRotateY.set(0);
    rawRotateX.set(0);
    rawShiftX.set(0);
    rawShiftY.set(0);
    rawSheenAlpha.set(0);
  };

  return (
    <div ref={frame} style={{ perspective: "1100px" }}>
      <motion.div
        onPointerMove={onPointerMove}
        onPointerLeave={onPointerLeave}
        style={{ rotateX, rotateY }}
        className="cul-portrait-ground relative aspect-[5/7] overflow-hidden rounded-panel shadow-e2"
      >
        {/* The monogram sits under the image as the fallback ground. */}
        <div className="absolute inset-0 grid place-items-center">
          <span className="font-display text-7xl uppercase text-ink-faint">
            {player.full_name
              .split(/\s+/)
              .slice(0, 2)
              .map((word) => word[0])
              .join("")}
          </span>
        </div>

        {player.portrait_thumb_url && (
          <motion.img
            src={player.portrait_thumb_url}
            alt=""
            referrerPolicy="no-referrer"
            style={{ x: shiftX, y: shiftY }}
            className="cul-portrait absolute inset-0 size-full object-contain object-bottom px-6 pt-8"
            onError={(event) => {
              event.currentTarget.style.display = "none";
            }}
          />
        )}

        {/* The holographic sheen, pointer lit. Blend keeps it a light pass
            over the photo rather than a wash over the whole panel. */}
        <motion.div
          aria-hidden
          style={{ background: sheen, opacity: sheenAlpha }}
          className="pointer-events-none absolute inset-0 mix-blend-screen"
        />

        {/* A hairline that catches the tilt, so the edge reads as an object
            rather than a region. */}
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 rounded-panel ring-1 ring-inset ring-line-strong/60"
        />
      </motion.div>
    </div>
  );
}
