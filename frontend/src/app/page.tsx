import { redirect } from "next/navigation";

/**
 * Phase 3 builds the labeling surface and nothing else, so the root goes
 * straight there. Spec section 9's other ten dashboard routes are Phase 5.
 */
export default function Home() {
  redirect("/dashboard/label");
}
