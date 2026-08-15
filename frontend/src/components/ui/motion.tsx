"use client";

/**
 * The motion vocabulary, in one place so it is consistent and can be switched
 * off in one place too.
 *
 * Two rules the whole product follows.
 *
 * **Motion never carries information.** Everything animated here is also true
 * without the animation: a card that fades up says the same thing at rest, and
 * nothing appears only on hover. `prefers-reduced-motion` is honoured globally
 * in `globals.css` by collapsing every duration, and that must remain a
 * cosmetic change rather than one that hides content.
 *
 * **Nothing animates a number.** A count that ticks up from zero is a value the
 * reader watches being wrong on its way to being right, and on a surface whose
 * entire argument is that a number arrives with its denominator, that is the
 * wrong instinct. `Stat` and `ClaimCard` render their value immediately; only
 * the container moves.
 */

import { motion, useReducedMotion } from "framer-motion";

/** The house easing. Matches `--ease-out-quart` in the stylesheet. */
const EASE = [0.25, 1, 0.5, 1] as const;

/**
 * A page's contents, arriving in sequence.
 *
 * The stagger is small on purpose. A long cascade looks expensive on a
 * screenshot and feels slow on the fifth visit, and this is a tool somebody
 * opens repeatedly.
 */
export function Stagger({
  children,
  className,
  delay = 0,
}: {
  children: React.ReactNode;
  className?: string;
  delay?: number;
}) {
  const reduced = useReducedMotion();
  return (
    <motion.div
      className={className}
      initial="hidden"
      animate="shown"
      variants={{
        hidden: {},
        shown: {
          transition: reduced
            ? {}
            : { staggerChildren: 0.045, delayChildren: delay },
        },
      }}
    >
      {children}
    </motion.div>
  );
}

/** One item inside a `Stagger`, or a standalone entrance when used alone. */
export function Rise({
  children,
  className,
}: {
  children: React.ReactNode;
  className?: string;
}) {
  const reduced = useReducedMotion();
  return (
    <motion.div
      className={className}
      variants={{
        hidden: reduced ? { opacity: 1 } : { opacity: 0, y: 8 },
        shown: {
          opacity: 1,
          y: 0,
          transition: { duration: reduced ? 0 : 0.34, ease: EASE },
        },
      }}
      initial="hidden"
      animate="shown"
    >
      {children}
    </motion.div>
  );
}
