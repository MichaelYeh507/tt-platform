"use client";

/**
 * A code-authored hero: the table unfolds from a folded rig, then holds a
 * looping stylized rally.
 *
 * Why this exists. The committed hero films are finite: `hero-loop.mp4` is a
 * 121 frame generation ping-ponged, so its camera reverses every 5.04 s, and
 * `hero-orbit.mp4` is all-intra precisely so it can be seeked, which leaves the
 * pointer-scrub viewer on a still frame until they move the mouse. Neither is a
 * continuous loop. This is: nothing here has a seam, because nothing here is a
 * recording. It is also resolution independent where both films are upscales,
 * and its finished state doubles as the reduced-motion still, so there is no
 * poster to drift out of sync.
 *
 * **The transformation is mechanically true, not invented.** A real tournament
 * table folds in half about its centre line, so the intro starts as a closed
 * clamshell at the net axis and swings open. The first attempt morphed a paddle
 * silhouette into the table and was rejected as awkward, correctly: it asked
 * the viewer to accept a shape becoming an unrelated shape.
 *
 * **The rotation constraint that shapes all of this.** `rotateX(θ)` scales an
 * element's on-screen height by `cos θ`, so it can only ever foreshorten the
 * drawn art further, never stand it up. The trapezoid the whole scene is built
 * on IS the flat, foreshortened state. Hinging two halves about a shared axis
 * works with that: at ±78 degrees each half collapses to almost nothing at the
 * net line, which is exactly what a closed table looks like from this camera,
 * and at 0 the transform is identity, so the arc, the bounce rings and the
 * comet all compose against geometry that was already verified.
 *
 * **The ball is fabricated and that is deliberate.** It is a title card, not
 * output. The project owner's call on 2026-08-17: a decorative arc is not a
 * metric, carries no denominator, and no API returns it, so hard rule 2 is not
 * engaged. The line held instead is that the fabrication must not impersonate
 * the product's own surfaces, so this reads as a broadcast bumper rather than
 * as `TrajectoryScene`: a comet streak on a schematic table, no axes, no
 * readout, and no numbers anywhere on the page.
 *
 * anime.js owns the timeline and framer-motion is untouched elsewhere: framer
 * drives React-bound springs (the pointer drifts, the Rise and Stagger
 * primitives) and anime drives SVG geometry, which framer has no vocabulary
 * for.
 */

import { useEffect, useRef, useState } from "react";
import {
  animate,
  createTimeline,
  stagger,
  steps as stepsEase,
  svg,
  utils,
} from "animejs";

/**
 * The table in one projection, hand authored rather than solved. A real
 * homography belongs in the pipeline; a hero wants a shape that reads, and the
 * two requirements do not agree.
 */
const TABLE = {
  farY: 640,
  farLeft: 620,
  farRight: 980,
  nearY: 800,
  nearLeft: 400,
  nearRight: 1200,
} as const;

/** Width of the table at a given depth, in the projection above. */
function edgeAt(y: number): [number, number] {
  const t = (y - TABLE.farY) / (TABLE.nearY - TABLE.farY);
  return [
    TABLE.farLeft + (TABLE.nearLeft - TABLE.farLeft) * t,
    TABLE.farRight + (TABLE.nearRight - TABLE.farRight) * t,
  ];
}

// The net sits at mid depth, which is not mid height: foreshortening puts it
// above the visual centre of the slab. It is also the hinge axis.
const NET_Y = 720;
const NET_TOP = 682;
const [NET_LEFT, NET_RIGHT] = edgeAt(NET_Y);

/** The two halves, as the plates that swing about the net axis. */
const FAR_PLATE = `M ${TABLE.farLeft} ${TABLE.farY} L ${TABLE.farRight} ${TABLE.farY} L ${NET_RIGHT} ${NET_Y} L ${NET_LEFT} ${NET_Y} Z`;
const NEAR_PLATE = `M ${NET_LEFT} ${NET_Y} L ${NET_RIGHT} ${NET_Y} L ${TABLE.nearRight} ${TABLE.nearY} L ${TABLE.nearLeft} ${TABLE.nearY} Z`;

/**
 * How far each half is folded up before it swings down. At this angle each
 * plate is squashed to cos(78) of its height, about a quarter, which from this
 * camera reads as a closed table standing at the centre line.
 */
const FOLD_DEG = 78;

/**
 * How many discrete states the transformation snaps through. This is the whole
 * difference between a robot and a ribbon: with a continuous ease the assembly
 * reads as liquid, and the brief called for mechanical. Every property that
 * moves during the unfold shares this count so the plates, the hinge and the
 * brackets land on the same frames.
 */
const STEPS = 7;
/**
 * A finer step count for the unfold itself.
 *
 * STEPS at 7 across a 940 ms swing is one update every 134 ms, an effective
 * 7.5 fps, which reads as lag rather than as mechanism. 16 is still visibly
 * quantised, about 17 fps, but the plates travel instead of teleporting. The
 * coarse count stays on the short accents (bolts, brackets, scan) where a hard
 * snap over 300 ms is the point and there is no travel to stutter.
 */
const UNFOLD_STEPS = 16;
/**
 * The stepped ease, built from the factory rather than named as a string.
 *
 * Two traps, both paid for. `ease: "steps(7)"` is NOT recognised and falls back
 * to linear WITHOUT warning, which is the worse of the two because the failure
 * is invisible: the animation still plays, it is just smooth. Caught by
 * measuring the computed matrix mid-transform and finding it exactly
 * proportional to elapsed time. And the factory is `steps`, exported at the
 * package root; `eases` is a separate parser object that does not carry it, so
 * `eases.steps` throws at module scope and takes the component with it.
 */
const MECH = stepsEase(STEPS);
const MECH_FINE = stepsEase(UNFOLD_STEPS);

/** Ribs across each half, parallel to the net, at their projected widths. */
const FAR_RIBS = [660, 680, 700].map((y) => ({ y, edges: edgeAt(y) }));
const NEAR_RIBS = [740, 760, 780].map((y) => ({ y, edges: edgeAt(y) }));

/** Ribs running far to near, so the plates read as framed panels. */
const SPARS = [0.25, 0.5, 0.75];

/**
 * The hinge, drawn as concentric rings at each end of the net axis. The rings
 * are perpendicular to the axis, so from this camera they are tall narrow
 * ellipses.
 */
const HINGE_RINGS = [
  { rx: 8, ry: 20 },
  { rx: 13, ry: 32 },
  { rx: 18, ry: 44 },
  { rx: 23, ry: 56 },
];

/** Legs. The far pair is short and sits behind the plates, half occluded. */
const LEGS = [
  { x1: 502, y1: 816, x2: 516, y2: 884, w: 5, o: 0.85 },
  { x1: 1098, y1: 816, x2: 1084, y2: 884, w: 5, o: 0.85 },
  { x1: 660, y1: 648, x2: 662, y2: 690, w: 3, o: 0.4 },
  { x1: 940, y1: 648, x2: 938, y2: 690, w: 3, o: 0.4 },
];

/** Under-frame. Cheap to draw and it is most of what reads as "machine". */
const BRACES = [
  "M 502 832 L 1098 832",
  "M 516 884 L 800 856",
  "M 1084 884 L 800 856",
  "M 516 860 L 1084 860",
];

/** Bolts at the joints that matter. */
const BOLTS = [
  [TABLE.farLeft, TABLE.farY],
  [TABLE.farRight, TABLE.farY],
  [TABLE.nearLeft, TABLE.nearY],
  [TABLE.nearRight, TABLE.nearY],
  [502, 818],
  [1098, 818],
] as const;

/**
 * The rally, as one path. Two bounces, both on the slab and on opposite sides
 * of the net, because a ball that bounces twice on one side reads wrong to
 * anyone who has watched the sport. The second control point is lifted to
 * y=400 so the arc clears the net top by about 20 units.
 */
const BALL_PATH =
  "M 150 290 Q 400 620 690 760 Q 850 500 960 690 Q 1180 480 1470 240";
/**
 * The two contact times are measured off the path, not guessed. anime
 * distributes a motion path by ARC LENGTH, and the three segments here are 723,
 * 369 and 681 user units of a 1773 unit total, so the junctions land at 0.408
 * and 0.616 of the traverse rather than at the thirds an even split would put
 * them. Guessed values of 820 and 1640 ms pulsed the first ring a quarter
 * second before the ball arrived. Re-measure with `path.getTotalLength()` on
 * the sub-paths if BALL_PATH changes.
 */
const BOUNCES = [
  { x: 690, y: 760, at: 1060 },
  { x: 960, y: 690, at: 1602 },
] as const;

/** One traverse of the arc, then a beat of empty stage before it repeats. */
const TRAVERSE_MS = 2600;
const LOOP_MS = 4400;

/** The floor lines, converging on a point just behind the far edge. */
const GRID_X = [-520, -180, 160, 480, 800, 1120, 1440, 1780, 2120];
const HORIZON_Y = TABLE.farY + 26;

/**
 * Acquisition brackets: an L at each corner, framing the folded rig first and
 * then snapping to the table's own corners.
 *
 * The corner is baked into the path data rather than set with a `transform`
 * attribute. anime animates translateX/translateY through the STYLE transform,
 * and a style transform replaces an attribute transform entirely, so the
 * attribute version silently lost each bracket's corner and stepped it away
 * from the viewBox origin instead. Two of the four ended up parked in the
 * frame's top corners, which is how this was found.
 */
const CORNERS = [
  { from: [NET_LEFT - 20, NET_Y - 22], to: [TABLE.farLeft, TABLE.farY] },
  { from: [NET_RIGHT + 20, NET_Y - 22], to: [TABLE.farRight, TABLE.farY] },
  { from: [NET_RIGHT + 20, NET_Y + 22], to: [TABLE.nearRight, TABLE.nearY] },
  { from: [NET_LEFT - 20, NET_Y + 22], to: [TABLE.nearLeft, TABLE.nearY] },
] as const;
const ARM = 26;
const BRACKET_D = CORNERS.map(({ from }, index) => {
  const [x, y] = from;
  const sx = index === 0 || index === 3 ? 1 : -1; // which way the arm opens
  const sy = index < 2 ? 1 : -1;
  return `M ${x} ${y + ARM * sy} L ${x} ${y} L ${x + ARM * sx} ${y}`;
});

export function HeroAnime({ children }: { children: React.ReactNode }) {
  const scope = useRef<HTMLDivElement | null>(null);
  const [reduced, setReduced] = useState(false);

  useEffect(() => {
    const query = window.matchMedia("(prefers-reduced-motion: reduce)");
    const apply = () => setReduced(query.matches);
    apply();
    query.addEventListener("change", apply);
    return () => query.removeEventListener("change", apply);
  }, []);

  useEffect(() => {
    const root = scope.current;
    if (!root) return;

    const venue = svg.createDrawable(".ha-draw");
    const trail = svg.createDrawable("#ha-trail");

    // Reduced motion gets the finished machine and nothing that moves. The arc
    // and its trail are absent: a static comet with no ball on it reads as a
    // smear rather than as a rally.
    if (reduced) {
      utils.set(venue, { draw: "0 1" });
      utils.set([".ha-fade", ".ha-late"], { opacity: 1 });
      utils.set(".ha-letter", { opacity: 1, y: 0 });
      utils.set(".ha-plate", { rotateX: 0 });
      utils.set([".ha-leg", ".ha-net"], { scaleY: 1 });
      utils.set(".ha-hinge", { opacity: 0.55, scale: 1 });
      utils.set(".ha-bolt", { opacity: 0.7, scale: 1 });
      utils.set(
        [
          "#ha-trail",
          ".ha-ball",
          ".ha-pulse",
          ".ha-ghost",
          ".ha-bracket",
          ".ha-scan",
          ".ha-flash",
        ],
        { opacity: 0 },
      );
      return;
    }

    utils.set(".ha-letter", { opacity: 0, y: 26 });
    utils.set([".ha-fade", ".ha-late"], { opacity: 0 });
    utils.set(".ha-pulse", { opacity: 0 });
    utils.set("#ha-plate-far", { rotateX: -FOLD_DEG });
    utils.set("#ha-plate-near", { rotateX: FOLD_DEG });
    utils.set(".ha-leg", { scaleY: 0 });
    utils.set(".ha-net", { scaleY: 0 });
    utils.set(".ha-hinge", { opacity: 0, scale: 0.4 });
    utils.set(".ha-bolt", { opacity: 0, scale: 2.2 });

    // No explicit `duration` on the timeline. A timeline derives its length
    // from its children, and passing one alongside `loop` left the loop
    // bookkeeping inconsistent: the rally ran exactly once and parked the ball
    // on the last point of the path at opacity 0, which looks identical to a
    // timeline that never started. The sweep is what makes it LOOP_MS long.
    const rally = createTimeline({ loop: true, autoplay: false });

    // The comet. `draw` is a "start end" pair, so the trail's head is `end` and
    // it MUST equal the ball's progress at every instant or the streak detaches
    // from the ball. Two linear ramps sharing their anchors give that exactly:
    // end runs 0 to 0.3 while the ball runs 0 to 0.3, then both run to 1 over
    // the same remaining span. Evenly spaced keyframes do not, which is what
    // the first pass got wrong.
    rally.add(
      trail,
      {
        draw: [
          { to: "0 0", duration: 0 },
          { to: "0 0.3", duration: TRAVERSE_MS * 0.3, ease: "linear" },
          { to: "1 1", duration: TRAVERSE_MS * 0.7, ease: "linear" },
        ],
      },
      0,
    );

    const motion = svg.createMotionPath("#ha-path");
    rally.add(
      ".ha-ball",
      {
        translateX: motion.translateX,
        translateY: motion.translateY,
        duration: TRAVERSE_MS,
        ease: "linear",
      },
      0,
    );
    rally.add(
      ".ha-ball",
      {
        opacity: [
          { to: 1, duration: 120 },
          { to: 1, duration: TRAVERSE_MS - 360 },
          { to: 0, duration: 240 },
        ],
      },
      0,
    );

    BOUNCES.forEach((bounce, index) => {
      rally.add(
        `#ha-pulse-${index}`,
        {
          r: [6, 46],
          opacity: [
            { to: 0.55, duration: 90 },
            { to: 0, duration: 610 },
          ],
          duration: 700,
          ease: "outQuad",
        },
        bounce.at,
      );
    });

    // The house lights, sweeping the floor. Slower than the rally and
    // independent of it, so the two never land in a repeating pattern the eye
    // can lock onto.
    rally.add(
      ".ha-sweep",
      { translateX: [-2000, 2000], duration: LOOP_MS, ease: "inOutSine" },
      0,
    );

    // The assembly, in named beats. Every duration is a hold followed by a
    // snap rather than a glide: the eye reads mechanism from the pauses
    // between moves, not from the moves.
    const intro = createTimeline({ defaults: { ease: "outQuad" } })
      // ACQUIRE. Brackets punch in around the folded rig, so the first thing
      // on screen is the machine finding the object.
      .add(
        ".ha-bracket",
        {
          opacity: [0, 1],
          scale: [1.8, 1],
          duration: 240,
          delay: stagger(60),
          ease: "outExpo",
        },
        0,
      )
      // HINGE. Concentric rings seat and counter-rotate, then the axis draws
      // through them. This is the part the reference illustration is doing:
      // many small parts on one axis.
      .add(
        ".ha-hinge",
        {
          opacity: [0, 0.55],
          scale: [0.4, 1],
          // anime's FunctionValue declares every parameter optional, so a
          // handler with REQUIRED params fails to match it and TypeScript
          // falls back to EasingFunction, whose one argument then reads as
          // "too few arguments". Optional params are what make these assign.
          rotate: (_?: unknown, i?: number) => ((i ?? 0) % 2 ? -18 : 18),
          duration: 520,
          delay: stagger(60),
          ease: MECH,
        },
        180,
      )
      .add(
        svg.createDrawable("#ha-spindle"),
        { draw: ["0 0", "0 1"], duration: 340, ease: MECH },
        420,
      )
      // UNFOLD. Both halves swing off the shared axis on the same step count.
      // Ghost outlines tear behind each snap.
      .add(
        "#ha-plate-far",
        { rotateX: [-FOLD_DEG, 0], duration: 940, ease: MECH_FINE },
        720,
      )
      .add(
        "#ha-plate-near",
        { rotateX: [FOLD_DEG, 0], duration: 940, ease: MECH_FINE },
        720,
      )
      .add(
        ".ha-ghost",
        {
          opacity: [
            { to: 0.45, duration: 90 },
            { to: 0.45, duration: 700 },
            { to: 0, duration: 150 },
          ],
          translateX: (_?: unknown, i?: number) => ((i ?? 0) % 2 ? -22 : 22),
          duration: 940,
          ease: MECH_FINE,
        },
        720,
      )
      // The plate framing draws while the plates are still moving, so the
      // panels look built rather than printed.
      .add(
        svg.createDrawable(".ha-rib"),
        { draw: "0 1", duration: 620, delay: stagger(38), ease: MECH },
        900,
      )
      // SCAN. One pass down the seated table, stepped so it strobes.
      .add(
        ".ha-scan",
        {
          translateY: [620, 900],
          opacity: [
            { to: 0.7, duration: 60 },
            { to: 0, duration: 340 },
          ],
          duration: 400,
          ease: MECH,
        },
        1500,
      )
      // LOCK. Brackets travel to the table's corners, bolts drive in, flash,
      // then the brackets retract. The retraction matters: brackets left on
      // screen turn a transformation into a permanent HUD.
      .add(
        ".ha-bracket",
        {
          translateX: (_?: unknown, i?: number) =>
            CORNERS[i ?? 0].to[0] - CORNERS[i ?? 0].from[0],
          translateY: (_?: unknown, i?: number) =>
            CORNERS[i ?? 0].to[1] - CORNERS[i ?? 0].from[1],
          duration: 940,
          ease: MECH_FINE,
        },
        720,
      )
      .add(
        ".ha-bolt",
        {
          opacity: [0, 0.7],
          scale: [2.2, 1],
          rotate: 90,
          duration: 300,
          delay: stagger(45),
          ease: "outExpo",
        },
        1660,
      )
      // EXTRUDE. Legs telescope, the under-frame draws, the net rises. All
      // after the plates are seated, because a leg under a folded table is
      // nonsense.
      .add(
        ".ha-leg",
        { scaleY: [0, 1], duration: 300, delay: stagger(70), ease: MECH },
        1720,
      )
      .add(
        svg.createDrawable(".ha-brace"),
        { draw: "0 1", duration: 380, delay: stagger(55), ease: MECH },
        1860,
      )
      .add(".ha-net", { scaleY: [0, 1], duration: 380, ease: MECH }, 2020)
      .add(".ha-late", { opacity: [0, 1], duration: 420, delay: stagger(60) }, 1960)
      .add(
        ".ha-flash",
        {
          opacity: [
            { to: 0.16, duration: 60 },
            { to: 0, duration: 220 },
          ],
        },
        2320,
      )
      .add(
        ".ha-bracket",
        { opacity: 0, scale: 0.7, duration: 240, delay: stagger(45) },
        2380,
      )
      // The hinge rings dim to a trace once the table is real. Leaving them
      // bright keeps the eye on scaffolding instead of the product.
      .add(".ha-hinge", { opacity: 0.16, duration: 420 }, 2400)
      // The venue, last. It is context, and leading with it would give the
      // transformation a stage before there was anything to put on it.
      .add(".ha-fade", { opacity: [0, 1], duration: 900, delay: stagger(90) }, 2400)
      .add(
        venue,
        { draw: "0 1", duration: 1100, delay: stagger(55), ease: "inOutQuad" },
        2500,
      );

    // The wordmark rides its own animation rather than the timeline. It lands
    // early ON PURPOSE: this is a marketing page, and an earlier build held it
    // back to the lock beat at 1900 ms, which left a visitor looking at
    // geometry assembling for two seconds with no product name on screen.
    // Move the `start` if the drama is worth the bounce risk.
    animate(".ha-letter", {
      opacity: [0, 1],
      y: [26, 0],
      duration: 760,
      delay: stagger(45, { start: 300 }),
      ease: "outExpo",
    });

    intro.then(() => rally.play());

    // A handle for driving this from the browser while it is being designed.
    // The test suite cannot see whether an arc loops or whether a stepped ease
    // actually stepped; only the rendered page can.
    if (process.env.NODE_ENV !== "production") {
      (window as unknown as Record<string, unknown>).__heroAnime = {
        intro,
        rally,
      };
    }

    return () => {
      intro.pause();
      rally.pause();
      intro.revert();
      rally.revert();
    };
  }, [reduced]);

  return (
    <section
      ref={scope}
      className="relative flex min-h-[85vh] w-full items-start justify-center overflow-hidden"
    >
      <svg
        aria-hidden
        viewBox="0 0 1600 900"
        preserveAspectRatio="xMidYMid slice"
        className="absolute inset-0 size-full"
      >
        <defs>
          <radialGradient id="ha-floor" cx="50%" cy="50%" r="50%">
            <stop offset="0%" stopColor="var(--accent)" stopOpacity="0.20" />
            <stop offset="55%" stopColor="var(--accent)" stopOpacity="0.06" />
            <stop offset="100%" stopColor="var(--accent)" stopOpacity="0" />
          </radialGradient>
          <linearGradient id="ha-sweep-grad" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="var(--accent)" stopOpacity="0" />
            <stop offset="50%" stopColor="var(--accent)" stopOpacity="0.13" />
            <stop offset="100%" stopColor="var(--accent)" stopOpacity="0" />
          </linearGradient>
          <linearGradient id="ha-ring-grad" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="var(--accent)" stopOpacity="0" />
            <stop offset="18%" stopColor="var(--accent)" stopOpacity="0.55" />
            <stop offset="50%" stopColor="var(--accent)" stopOpacity="1" />
            <stop offset="82%" stopColor="var(--accent)" stopOpacity="0.55" />
            <stop offset="100%" stopColor="var(--accent)" stopOpacity="0" />
          </linearGradient>
          <filter id="ha-glow" x="-60%" y="-60%" width="220%" height="220%">
            <feGaussianBlur stdDeviation="7" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
          <filter id="ha-soft" x="-80%" y="-80%" width="260%" height="260%">
            <feGaussianBlur stdDeviation="16" />
          </filter>
        </defs>

        {/* The floor's pool of light, and the slab's shadow sitting in it. */}
        <ellipse
          className="ha-fade"
          cx="800"
          cy="740"
          rx="720"
          ry="260"
          fill="url(#ha-floor)"
        />
        <ellipse
          className="ha-fade"
          cx="800"
          cy="878"
          rx="480"
          ry="52"
          fill="#000"
          opacity="0.6"
          filter="url(#ha-soft)"
        />

        {/* The arena's LED roofline, the one motif carried over from the
            generated films so the two heroes are the same venue. */}
        <path
          className="ha-draw"
          d="M -60 760 C 380 300 1220 300 1660 760"
          fill="none"
          stroke="url(#ha-ring-grad)"
          strokeWidth="4.5"
          filter="url(#ha-glow)"
        />

        {/* Floor lines, converging behind the far edge. */}
        <g stroke="var(--line-strong)" strokeWidth="1.5" opacity="0.16">
          {GRID_X.map((x) => (
            <line
              key={x}
              className="ha-draw"
              x1="800"
              y1={HORIZON_Y}
              x2={x}
              y2="920"
            />
          ))}
        </g>

        {/* Legs and under-frame. Drawn before the plates so the far pair is
            occluded by them, which is what puts them behind the table. */}
        <g fill="none">
          {LEGS.map((leg, index) => (
            <line
              key={index}
              className="ha-leg"
              x1={leg.x1}
              y1={leg.y1}
              x2={leg.x2}
              y2={leg.y2}
              stroke="var(--line-strong)"
              strokeWidth={leg.w}
              opacity={leg.o}
              style={{ transformBox: "fill-box", transformOrigin: "top" }}
            />
          ))}
          {BRACES.map((d, index) => (
            <path
              key={index}
              className="ha-brace"
              d={d}
              stroke="var(--line-strong)"
              strokeWidth="2"
              opacity="0.45"
            />
          ))}
        </g>

        {/* The slab's fill and thickness arrive once the plates are seated.
            Filling them mid-swing makes the halves read as holes. */}
        <polygon
          className="ha-late"
          points={`${TABLE.farLeft},${TABLE.farY} ${TABLE.farRight},${TABLE.farY} ${TABLE.nearRight},${TABLE.nearY} ${TABLE.nearLeft},${TABLE.nearY}`}
          fill="var(--surface-1)"
          opacity="0.75"
        />
        <polygon
          className="ha-late"
          points={`${TABLE.nearLeft},${TABLE.nearY} ${TABLE.nearRight},${TABLE.nearY} ${TABLE.nearRight - 9},${TABLE.nearY + 17} ${TABLE.nearLeft + 9},${TABLE.nearY + 17}`}
          fill="var(--surface-0)"
        />

        {/* The two halves. `perspective` lives on the parent as a CSS property
            because anime composes transforms without a perspective() function,
            and transform-box plus a per-half origin puts each pivot on the
            shared net axis: bottom edge for the far half, top for the near. */}
        <g style={{ perspective: "1100px", transformStyle: "preserve-3d" }}>
          <g
            id="ha-plate-far"
            className="ha-plate"
            style={{ transformBox: "fill-box", transformOrigin: "center bottom" }}
          >
            <path
              className="ha-ghost"
              d={FAR_PLATE}
              fill="none"
              stroke="var(--accent)"
              strokeWidth="1.5"
              opacity="0"
            />
            {/* No glow filter on the plates. A feGaussianBlur has to
                re-rasterize every frame the element transforms, which is the
                most expensive thing you can animate in SVG and was a real part
                of why the unfold read as laggy. The stroke carries it alone;
                glow stays on the static roofline and on the ball. */}
            <path
              d={FAR_PLATE}
              fill="none"
              stroke="var(--accent)"
              strokeWidth="2.5"
            />
            {FAR_RIBS.map(({ y, edges }) => (
              <line
                key={y}
                className="ha-rib"
                x1={edges[0]}
                y1={y}
                x2={edges[1]}
                y2={y}
                stroke="var(--accent)"
                strokeWidth="1"
                opacity="0.3"
              />
            ))}
            {SPARS.map((f) => (
              <line
                key={f}
                className="ha-rib"
                x1={TABLE.farLeft + 360 * f}
                y1={TABLE.farY}
                x2={NET_LEFT + 580 * f}
                y2={NET_Y}
                stroke="var(--ink)"
                strokeWidth="1"
                opacity={f === 0.5 ? 0.5 : 0.22}
              />
            ))}
          </g>

          <g
            id="ha-plate-near"
            className="ha-plate"
            style={{ transformBox: "fill-box", transformOrigin: "center top" }}
          >
            <path
              className="ha-ghost"
              d={NEAR_PLATE}
              fill="none"
              stroke="var(--ink)"
              strokeWidth="1.5"
              opacity="0"
            />
            <path
              d={NEAR_PLATE}
              fill="none"
              stroke="var(--accent)"
              strokeWidth="2.5"
            />
            {NEAR_RIBS.map(({ y, edges }) => (
              <line
                key={y}
                className="ha-rib"
                x1={edges[0]}
                y1={y}
                x2={edges[1]}
                y2={y}
                stroke="var(--accent)"
                strokeWidth="1"
                opacity="0.3"
              />
            ))}
            {SPARS.map((f) => (
              <line
                key={f}
                className="ha-rib"
                x1={NET_LEFT + 580 * f}
                y1={NET_Y}
                x2={TABLE.nearLeft + 800 * f}
                y2={TABLE.nearY}
                stroke="var(--ink)"
                strokeWidth="1"
                opacity={f === 0.5 ? 0.5 : 0.22}
              />
            ))}
          </g>
        </g>

        {/* The hinge: concentric rings on the axis at each end, plus the axis
            itself. This is the reference illustration's move, many small parts
            sharing one centreline. */}
        <g fill="none" stroke="var(--accent)">
          {[NET_LEFT, NET_RIGHT].map((cx) =>
            HINGE_RINGS.map((ring, index) => (
              <ellipse
                key={`${cx}-${index}`}
                className="ha-hinge"
                cx={cx}
                cy={NET_Y}
                rx={ring.rx}
                ry={ring.ry}
                strokeWidth={index === 0 ? 2.5 : 1.2}
                opacity="0"
                style={{ transformBox: "fill-box", transformOrigin: "center" }}
              />
            )),
          )}
          <path
            id="ha-spindle"
            d={`M ${NET_LEFT - 30} ${NET_Y} L ${NET_RIGHT + 30} ${NET_Y}`}
            strokeWidth="1.5"
            opacity="0.5"
          />
        </g>

        {/* Bolts at the joints that matter. */}
        <g fill="none" stroke="var(--accent)" strokeWidth="1.6">
          {BOLTS.map(([x, y], index) => (
            <path
              key={index}
              className="ha-bolt"
              d={`M ${x - 6} ${y} L ${x + 6} ${y} M ${x} ${y - 6} L ${x} ${y + 6}`}
              opacity="0"
              style={{ transformBox: "fill-box", transformOrigin: "center" }}
            />
          ))}
        </g>

        {/* The net, rising after the plates seat. */}
        <g
          className="ha-net"
          style={{ transformBox: "fill-box", transformOrigin: "bottom" }}
        >
          {/* Mesh, not a slab. The table surface is `surface-1` and the net
              used to be a `surface-0` fill at 0.72, which made it darker than
              what it sits on and read as a hole punched through the middle of
              the table. A net is translucent, so it is a faint wash plus
              actual mesh lines. */}
          <polygon
            className="ha-late"
            points={`${NET_LEFT},${NET_Y} ${NET_RIGHT},${NET_Y} ${NET_RIGHT},${NET_TOP} ${NET_LEFT},${NET_TOP}`}
            fill="var(--surface-0)"
            opacity="0.28"
          />
          <g className="ha-late" stroke="var(--ink)" strokeWidth="0.75" opacity="0">
            {Array.from({ length: 25 }, (_, i) => {
              const x = NET_LEFT + ((NET_RIGHT - NET_LEFT) * i) / 24;
              return (
                <line key={i} x1={x} y1={NET_TOP} x2={x} y2={NET_Y} opacity="0.22" />
              );
            })}
            <line
              x1={NET_LEFT}
              y1={(NET_TOP + NET_Y) / 2}
              x2={NET_RIGHT}
              y2={(NET_TOP + NET_Y) / 2}
              opacity="0.16"
            />
          </g>
          {/* The tape along the top is the only bright part of the net. The
              band under it stays dark: filled with ink at any opacity it reads
              as a pale wall across the frame, which an earlier pass did. */}
          <line
            x1={NET_LEFT - 16}
            y1={NET_TOP}
            x2={NET_RIGHT + 16}
            y2={NET_TOP}
            stroke="var(--ink)"
            strokeWidth="2"
            opacity="0.42"
          />
          <line
            x1={NET_LEFT - 16}
            y1={NET_TOP - 6}
            x2={NET_LEFT - 16}
            y2={NET_Y + 8}
            stroke="var(--ink)"
            strokeWidth="3"
            opacity="0.55"
          />
          <line
            x1={NET_RIGHT + 16}
            y1={NET_TOP - 6}
            x2={NET_RIGHT + 16}
            y2={NET_Y + 8}
            stroke="var(--ink)"
            strokeWidth="3"
            opacity="0.55"
          />
        </g>

        {/* Acquisition brackets. */}
        <g>
          {CORNERS.map((_, index) => (
            <path
              key={index}
              id={`ha-bracket-${index}`}
              className="ha-bracket"
              d={BRACKET_D[index]}
              fill="none"
              stroke="var(--accent)"
              strokeWidth="3"
              opacity="0"
              style={{ transformBox: "fill-box", transformOrigin: "center" }}
            />
          ))}
        </g>

        {/* Bounce pulses, keyed to the two contact points on the arc. */}
        {BOUNCES.map((bounce, index) => (
          <circle
            key={index}
            id={`ha-pulse-${index}`}
            className="ha-pulse"
            cx={bounce.x}
            cy={bounce.y}
            r="6"
            fill="none"
            stroke="var(--accent)"
            strokeWidth="2"
          />
        ))}

        {/* The arc twice over: one invisible copy sampled for the ball's
            position, one stroked copy animated as the comet. Two elements
            rather than one, so the drawable's dash arithmetic and the motion
            path's length sampling never touch the same attributes. */}
        <path id="ha-path" d={BALL_PATH} fill="none" stroke="none" />
        <path
          id="ha-trail"
          d={BALL_PATH}
          fill="none"
          stroke="var(--accent)"
          strokeWidth="3"
          strokeLinecap="round"
          filter="url(#ha-glow)"
        />

        <g className="ha-ball" opacity="0">
          <circle
            cx="0"
            cy="0"
            r="16"
            fill="var(--accent)"
            opacity="0.22"
            filter="url(#ha-soft)"
          />
          <circle cx="0" cy="0" r="7.5" fill="#fff" filter="url(#ha-glow)" />
        </g>

        {/* The scan pass during assembly, and the lock flash when the table
            finishes seating. */}
        <rect
          className="ha-scan"
          x="0"
          y="0"
          width="1600"
          height="3"
          fill="var(--accent)"
          opacity="0"
          style={{ mixBlendMode: "screen" }}
        />
        <rect
          className="ha-flash"
          width="1600"
          height="900"
          fill="var(--accent)"
          opacity="0"
          style={{ mixBlendMode: "screen" }}
        />

        {/* House lights. Skewed so the beam rakes the floor rather than
            standing upright, and screened so it lifts rather than washes. */}
        <rect
          className="ha-sweep"
          x="-300"
          y="-200"
          width="600"
          height="1300"
          fill="url(#ha-sweep-grad)"
          transform="skewX(-14)"
          style={{ mixBlendMode: "screen" }}
        />
      </svg>

      {/* A scrim so the copy holds its contrast, fading to the page ground at
          the bottom so the hero hands over rather than stopping. */}
      <div
        aria-hidden
        className="absolute inset-0 bg-gradient-to-b from-surface-0/70 via-transparent to-surface-0"
      />

      <div className="relative z-10 w-full">{children}</div>
    </section>
  );
}

/**
 * The wordmark, split per character so the letters can stagger in. Exported
 * separately because the hero's copy is the page's business and this
 * component's business is the stage.
 */
export function HeroWordmark() {
  return (
    <span className="inline-flex">
      {"EDGE".split("").map((char, index) => (
        <span key={`e${index}`} className="ha-letter inline-block">
          {char}
        </span>
      ))}
      {"BALL".split("").map((char, index) => (
        <span key={`b${index}`} className="ha-letter inline-block text-accent">
          {char}
        </span>
      ))}
    </span>
  );
}
