"use client";

/**
 * The browser's Supabase client, used for sign-in and for nothing else.
 *
 * Data does not come through here. Every read and write goes to the FastAPI
 * backend, which verifies the access token and then applies the identity to a
 * Postgres session so the policies in 0002_rls.sql decide what is visible. The
 * PostgREST endpoint this client could also talk to would enforce the same
 * policies, but it would be a second path to the same tables with its own
 * shape, and the development-frame guard and the freeze semantics live on the
 * API side. One door.
 *
 * The anon key is safe in a browser bundle because it grants nothing on its
 * own: it is a public identifier that RLS filters. The service_role key bypasses
 * RLS entirely and must never appear in anything prefixed NEXT_PUBLIC_.
 *
 * **The client is built on first use rather than at import.** A `"use client"`
 * module is still evaluated during Next's prerender pass, so throwing at module
 * scope for missing configuration fails `next build` on a machine that has not
 * been configured yet, which is every fresh clone. Phase 6's exit condition is a
 * stranger running this in five minutes, and a build that cannot complete
 * without credentials is the opposite of that. Deferring the check moves the
 * error to the moment somebody actually tries to sign in, where it can say what
 * to do about it.
 */

import { createClient, type SupabaseClient } from "@supabase/supabase-js";

let client: SupabaseClient | null = null;

export function supabaseConfigured(): boolean {
  return Boolean(
    process.env.NEXT_PUBLIC_SUPABASE_URL &&
      process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY,
  );
}

export function getSupabase(): SupabaseClient {
  if (client) return client;

  const url = process.env.NEXT_PUBLIC_SUPABASE_URL;
  const anonKey = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY;
  if (!url || !anonKey) {
    throw new Error(
      "NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_ANON_KEY are not set. " +
        "Copy frontend/.env.example to frontend/.env.local and fill them in " +
        "from Supabase Settings, API. Use the anon or publishable key, never " +
        "the service_role key.",
    );
  }

  client = createClient(url, anonKey, {
    auth: { persistSession: true, autoRefreshToken: true },
  });
  return client;
}
