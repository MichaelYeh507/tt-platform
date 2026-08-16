/**
 * The loading shape. A featureless pulsing block holding the space a card
 * will occupy once its data arrives.
 *
 * Deliberately unlike the gated state. A gated card is a designed, first
 * class thing: same mass as a measured card, hatched well, a count of labels.
 * A skeleton is the absence of an answer, not an answer, so it carries no
 * border treatment, no well, and no text, and it pulses. The two must never
 * be mistaken for each other, because one says "not measurable yet" and the
 * other says "still asking".
 *
 * The pulse dies under `prefers-reduced-motion` via the global rule, leaving
 * a static placeholder, which is the correct resting state.
 */

import { cn } from "@/lib/cn";

export function Skeleton({ className }: { className?: string }) {
  return (
    <div
      aria-hidden
      className={cn(
        "animate-pulse rounded-card border border-line/40 bg-fill/60",
        className,
      )}
    />
  );
}

/** A grid of card sized skeletons, for a section still fetching. */
export function SkeletonCards({
  count,
  className,
  cardClassName = "h-40",
}: {
  count: number;
  className?: string;
  cardClassName?: string;
}) {
  return (
    <div className={className}>
      {Array.from({ length: count }, (_, index) => (
        <Skeleton key={index} className={cardClassName} />
      ))}
    </div>
  );
}
