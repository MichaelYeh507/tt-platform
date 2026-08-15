import { redirect } from "next/navigation";

/**
 * The root goes to the evidence page.
 *
 * Not to the match list, and the choice is the argument. Spec section 9 calls
 * `/dashboard/evidence` the differentiating surface, and it is the one a visitor
 * should meet first: every number the system holds, with the denominator it was
 * computed over and the interval around it, and the gated cards for the three
 * metrics that have no labels behind them at all.
 *
 * Landing on the analytics instead would show the charts before the caveats,
 * which is the reading order this project exists to reverse.
 */
export default function Home() {
  redirect("/dashboard/evidence");
}
