"use client";

/**
 * The signed in session, or null.
 *
 * Lifted out of `dashboard/label/page.tsx` when the evidence surface needed the
 * same three states. Every surface in spec section 9 needs them, because the
 * exit condition was restated on 2026-08-14 to a **signed in** stranger: the
 * evidence tables have no anon select policy, so an unauthenticated read
 * returns zero rows rather than an error and would render as a project with no
 * measurements.
 */

import { useEffect, useState } from "react";
import type { Session } from "@supabase/supabase-js";

import { getSupabase, supabaseConfigured } from "@/lib/supabase";

export interface SessionState {
  session: Session | null;
  /** False until the first `getSession` resolves. Distinguishes "not signed
   *  in" from "not asked yet", which look identical and are not. */
  ready: boolean;
  configured: boolean;
}

export function useSession(): SessionState {
  const [session, setSession] = useState<Session | null>(null);
  const [ready, setReady] = useState(false);

  // Derived, not state. NEXT_PUBLIC_ variables are inlined at build time, so
  // this is constant and identical on server and client, which is what keeps
  // hydration consistent.
  const configured = supabaseConfigured();

  useEffect(() => {
    if (!configured) return;
    getSupabase()
      .auth.getSession()
      .then(({ data }) => {
        setSession(data.session);
        setReady(true);
      });
    const { data } = getSupabase().auth.onAuthStateChange((_event, next) =>
      setSession(next),
    );
    return () => data.subscription.unsubscribe();
  }, [configured]);

  return { session, ready, configured };
}
