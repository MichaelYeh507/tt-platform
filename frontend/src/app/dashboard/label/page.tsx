"use client";

/**
 * `/dashboard/label`, the only route this phase builds.
 *
 * Spec section 9 lists eleven dashboard routes. The other ten are Phase 5, and
 * CLAUDE.md is explicit that creating a Next.js app for labeling is not
 * permission to build the analytics dashboard. Phase 3 before Phase 5 is
 * deliberate because labeling is the only irreplaceable work in the project, so
 * absorbing Phase 5 into it would change the risk row rather than save time.
 *
 * This file is the shell around `LabelTool`: sign in, choose or create a set,
 * and freeze. The labeling itself is the component.
 */

import { useCallback, useEffect, useState } from "react";
import type { Session } from "@supabase/supabase-js";

import LabelTool from "./LabelTool";
import { ApiError, api, type LabelSet, type Video } from "@/lib/api";
import { getSupabase, supabaseConfigured } from "@/lib/supabase";

const DEFAULT_PROTOCOL = [
  "Mark a start on the first frame of the serve motion that produces the rally,",
  "and an end on the first frame after the last ball contact of the point.",
  "A boundary is one event: a rally contributes two.",
  "If the start or end genuinely cannot be placed within a few frames, mark it",
  "and flag it ambiguous rather than guessing.",
].join(" ");

export default function LabelPage() {
  const [session, setSession] = useState<Session | null>(null);
  const [ready, setReady] = useState(false);
  const [sets, setSets] = useState<LabelSet[]>([]);
  const [videos, setVideos] = useState<Video[]>([]);
  const [active, setActive] = useState<LabelSet | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [name, setName] = useState("rally boundaries");

  // Derived, not state. `NEXT_PUBLIC_` variables are inlined at build time, so
  // this is a constant and identical on the server and the client, which is
  // what keeps hydration consistent. Discovering it in an effect would also
  // mean a synchronous state write on first render.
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

  const load = useCallback(async () => {
    if (!session) return;
    try {
      const [labelSets, sources] = await Promise.all([
        api.listLabelSets("rally_boundary"),
        api.listVideos(),
      ]);
      setSets(labelSets);
      setVideos(sources);
      setError(null);
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? `${caught.message} (is the backend running on ${process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"}?)`
          : String(caught),
      );
    }
  }, [session]);

  useEffect(() => {
    // Wrapped rather than called directly: `load` writes state, and doing that
    // synchronously from an effect body triggers a cascading render.
    const timer = setTimeout(() => void load(), 0);
    return () => clearTimeout(timer);
  }, [load]);

  const signIn = async (event: React.FormEvent) => {
    event.preventDefault();
    const { error: caught } = await getSupabase().auth.signInWithOtp({
      email,
      options: { emailRedirectTo: window.location.href },
    });
    if (caught) setError(caught.message);
    else setSent(true);
  };

  const create = async () => {
    try {
      const made = await api.createLabelSet({
        name,
        target: "rally_boundary",
        protocol_note: DEFAULT_PROTOCOL,
      });
      setSets((current) => [made, ...current]);
      setActive(made);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : String(caught));
    }
  };

  const freeze = async (labelSet: LabelSet) => {
    const confirmed = window.confirm(
      `Freeze "${labelSet.name}"?\n\n` +
        "Freezing is permanent. No label can be added, changed or removed " +
        "afterwards, and it is the precondition for running the evaluation " +
        "harness against this set.",
    );
    if (!confirmed) return;
    try {
      const result = await api.freeze(labelSet.id);
      window.alert(result.message);
      await load();
      setActive(null);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : String(caught));
    }
  };

  if (!configured) {
    // Said here rather than thrown at import, so a fresh clone builds and the
    // error names the file to edit instead of a stack frame.
    return (
      <Shell>
        <h1 className="text-xl font-semibold">Not configured yet</h1>
        <p className="mt-4 text-sm text-neutral-300">
          Copy <code>frontend/.env.example</code> to{" "}
          <code>frontend/.env.local</code> and set{" "}
          <code>NEXT_PUBLIC_SUPABASE_URL</code> and{" "}
          <code>NEXT_PUBLIC_SUPABASE_ANON_KEY</code> from Supabase Settings, API.
        </p>
        <p className="mt-2 text-sm text-neutral-500">
          Use the anon or publishable key. The service_role key bypasses row
          level security entirely and must never reach a browser bundle.
        </p>
      </Shell>
    );
  }

  if (!ready) {
    return <Shell>loading</Shell>;
  }

  if (!session) {
    return (
      <Shell>
        <h1 className="text-xl font-semibold">Sign in to label</h1>
        {sent ? (
          <p className="mt-4 text-sm text-neutral-300">
            Check {email} for a sign-in link.
          </p>
        ) : (
          <form onSubmit={signIn} className="mt-4 flex gap-2">
            <input
              type="email"
              required
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              placeholder="you@example.com"
              className="flex-1 rounded bg-neutral-900 px-3 py-2 text-sm"
            />
            <button className="rounded bg-sky-600 px-4 py-2 text-sm font-semibold">
              send link
            </button>
          </form>
        )}
        {error && <p className="mt-4 text-sm text-rose-400">{error}</p>}
      </Shell>
    );
  }

  if (active) {
    return (
      <div>
        <div className="flex items-center justify-between bg-neutral-900 px-6 py-2 text-sm">
          <button
            onClick={() => setActive(null)}
            className="text-neutral-400 hover:text-neutral-200"
          >
            back to sets
          </button>
          {!active.frozen_at && (
            <button
              onClick={() => void freeze(active)}
              className="rounded bg-amber-700 px-3 py-1 font-semibold text-white"
            >
              freeze this set
            </button>
          )}
        </div>
        <LabelTool labelSet={active} videos={videos} />
      </div>
    );
  }

  return (
    <Shell>
      <div className="flex items-baseline justify-between">
        <h1 className="text-xl font-semibold">Rally boundary label sets</h1>
        <button
          onClick={() => void getSupabase().auth.signOut()}
          className="text-sm text-neutral-400 hover:text-neutral-200"
        >
          sign out
        </button>
      </div>

      {error && (
        <p className="mt-4 rounded border border-rose-900 bg-rose-950/40 p-3 text-sm text-rose-300">
          {error}
        </p>
      )}

      {videos.length === 0 && (
        <p className="mt-4 rounded border border-amber-900 bg-amber-950/30 p-3 text-sm text-amber-200">
          No videos are registered to you. Run{" "}
          <code>python fetch.py --only 01,03,10,301 --verify --register</code> in{" "}
          <code>backend/</code>, then{" "}
          <code>python scripts/prepare_labeling_media.py --all-fetched</code>.
        </p>
      )}

      <ul className="mt-6 space-y-2">
        {sets.map((labelSet) => (
          <li key={labelSet.id}>
            <button
              onClick={() => setActive(labelSet)}
              className="flex w-full items-baseline justify-between rounded bg-neutral-900 px-4 py-3 text-left hover:bg-neutral-800"
            >
              <span>
                <span className="font-medium">{labelSet.name}</span>
                <span className="ml-2 text-xs text-neutral-500">
                  {new Date(labelSet.created_at).toLocaleDateString()}
                </span>
              </span>
              <span className="text-xs">
                {labelSet.frozen_at ? (
                  <span className="text-amber-400">frozen</span>
                ) : (
                  <span className="text-emerald-400">open</span>
                )}
              </span>
            </button>
          </li>
        ))}
      </ul>

      <div className="mt-8 rounded border border-neutral-800 p-4">
        <h2 className="text-sm font-semibold">New set</h2>
        <p className="mt-1 text-xs text-neutral-500">
          The protocol note is recorded at creation, because one written
          afterwards describes what was done rather than constraining it.
        </p>
        <div className="mt-3 flex gap-2">
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            className="flex-1 rounded bg-neutral-900 px-3 py-2 text-sm"
          />
          <button
            onClick={() => void create()}
            className="rounded bg-sky-600 px-4 py-2 text-sm font-semibold"
          >
            create
          </button>
        </div>
        <p className="mt-3 text-xs text-neutral-500">{DEFAULT_PROTOCOL}</p>
      </div>
    </Shell>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <main className="mx-auto min-h-screen max-w-3xl bg-neutral-950 px-6 py-12 text-neutral-100">
      {children}
    </main>
  );
}
