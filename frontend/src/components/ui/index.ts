/**
 * The primitive layer.
 *
 * Everything visual in this app is built from these. Adding a variant here is
 * right; hand writing a panel at a call site is how fifteen drifting copies of
 * one card happened, which is the measured cause of the design review verdict on
 * 2026-08-14.
 */

export { AmbientBackdrop } from "./ambient";
export { Badge, type BadgeProps } from "./badge";
export { Button, buttonVariants, type ButtonProps } from "./button";
export {
  Card,
  CardBody,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
  type CardProps,
} from "./card";
export { EmptyState } from "./empty-state";
export { Rise, Stagger } from "./motion";
export { PageShell, SectionHeading } from "./section";
export { Skeleton, SkeletonCards } from "./skeleton";
export { RateWithoutDenominator, Stat, assertNotABareRate } from "./stat";
