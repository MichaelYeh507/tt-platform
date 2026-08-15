/**
 * The motion background. One generated still of an empty broadcast arena,
 * drifting slowly, under a scrim that fades it into the page ground.
 *
 * The image is `public/ambient-arena.webp`, generated 2026-08-15 with the
 * MagicPath image CLI and committed under the amended hard rule 4: a product
 * asset this project created, 88 KB against the 10 MB budget. It is not
 * corpus footage and nothing measures anything on it; it is atmosphere.
 *
 * Motion is transform and opacity only, so it stays on the compositor and
 * costs no layout or paint while the panels above it run backdrop blur. The
 * global `prefers-reduced-motion` rule in `globals.css` zeroes the animation
 * durations, so this holds still for anyone who asked things to hold still.
 *
 * Dark theme only. The still is a near-black scene; under the light theme it
 * would sit as a dark slab behind a light page, so light keeps its existing
 * page wash instead and this renders nothing.
 *
 * When a generated video loop exists, it drops in here as a `<video>` with
 * this image as its poster, and nothing outside this file changes.
 */

import { cn } from "@/lib/cn";

export function AmbientBackdrop({
  strength = "full",
}: {
  /**
   * `full` for arrival moments, sign in and the matches index. `dim` behind
   * anything data dense, because motion under a table of intervals fights the
   * reading.
   */
  strength?: "full" | "dim";
}) {
  return (
    <div
      aria-hidden
      className={cn(
        "pointer-events-none fixed inset-0 -z-10 hidden overflow-hidden dark:block",
        strength === "full" ? "opacity-70" : "opacity-25",
      )}
    >
      {/* Fills the viewport at rest; the animation only ever scales it up, so
          no edge is exposed and the reduced-motion resting state is correct. */}
      <img
        src="/ambient-arena.webp"
        alt=""
        className="ambient-drift absolute inset-0 size-full object-cover"
      />
      {/* The spotlight haze, breathing. A second layer of the same accent the
          tokens already own, not a new colour. Centered by margin rather than
          transform so the keyframes own the transform channel alone. */}
      <div className="ambient-breathe absolute left-1/2 top-[12%] -ml-[22rem] size-[44rem] rounded-full bg-accent/10 blur-[90px]" />
      {/* The scrim. The scene fades into the page ground so content at the
          bottom of the viewport sits on the surface tokens it was built for. */}
      <div className="absolute inset-0 bg-gradient-to-b from-transparent via-surface-0/45 to-surface-0" />
    </div>
  );
}
