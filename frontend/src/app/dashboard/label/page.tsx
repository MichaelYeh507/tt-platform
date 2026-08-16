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
import { Badge, Button, Card, PageShell } from "@/components/ui";

/**
 * Recorded at creation and fixed for the life of the set. Spec section 8: a
 * protocol written afterwards describes what was done rather than constraining
 * it.
 *
 * START is the racket contact that puts the ball into play, matching TTHQ.
 * Decided 2026-08-13 after measuring where their `Begin` actually sits: over
 * their 28 annotated serves it is a median of 7 frames before the first bounce,
 * where a toss release predicts about 23 and a strike about 5.
 *
 * ITTF Law 2.5.1 puts the ball in play earlier, at the toss release, and that
 * was the first choice. It was reversed for two reasons that both matter more
 * than being right about the rulebook.
 *
 * The segmenter fires at the toss: `PROJECT-STATE` measures its starts running
 * early by a median of 17.5 frames against TTHQ's strike-based `Begin`, which is
 * the flight time of a legal 16 cm toss. Labeling at the toss would therefore
 * produce a Phase 4 boundary offset near zero, and no reader could distinguish a
 * well calibrated segmenter from a definition chosen to make it look calibrated.
 * Labeling at the strike produces an offset near 17.5 that nobody can accuse
 * this project of engineering.
 *
 * And the strike is the crisper frame. At release the ball separates from the
 * palm gradually, about 3 cm in the first frame; at the strike it goes from
 * momentarily stationary to 15 to 25 m/s between one frame and the next.
 *
 * The 0.36 s of toss is not lost. It is a measured constant and Phase 5 can add
 * it back if a rally duration should ever be rules correct.
 */
const DEFAULT_PROTOCOL = [
  "START: the frame of the racket contact that serves the ball into play. This",
  "is the first frame in which the ball has left the bat, and it matches TTHQ's",
  "own Begin. ITTF Law 2.5.1 puts the ball in play earlier, at the toss release,",
  "which is about 18 frames sooner at 50 fps; that is deliberately not used",
  "here, because the segmenter fires at the toss and labeling there would make",
  "its boundary offset look good for a reason that is about the definition.",
  "END: the frame of the last contact the ball makes with a racket or with the",
  "table, whichever is later. A ball hit into the net ends at the racket",
  "contact that sent it there; a ball hit long ends at that racket contact; a",
  "point won on the table ends at the final bounce. The ball reaching the floor",
  "afterwards is not part of the rally.",
  "A boundary is one event, so a rally contributes two.",
  "AMBIGUOUS: if the serve contact or the final contact is occluded, off frame,",
  "or otherwise cannot be placed within a few frames, mark the best guess and",
  "press A. A logged uncertainty is worth more than a guess that later reads as",
  "ground truth.",
  "A SERVICE LET is a rally and is marked as one. The ball was in play, it is",
  "the main camera, and the segmenter firing there is correct rather than a",
  "false positive, so leaving it unmarked would penalise it for being right.",
  "ITTF puts the ball in play until the rally is decided as a let or a point, so",
  "a let is a completed rally that scored nothing and the replayed point is a",
  "second rally: mark both. Press N while marking a let, which records that it",
  "was one. It still counts toward the target; the flag exists only so a one",
  "second non-point can be kept out of a rally length distribution later.",
  "REPLAYS are not rallies and are never marked as one. A slow motion replay is",
  "the same point again from a different camera, and there is one calibration",
  "per video fitted to the main camera, so a replay's bounce coordinates would",
  "be projected through the wrong homography entirely. Mark a replay's start and",
  "end with R held on, which records it as a replay rather than a rally: it",
  "never counts toward the 200 boundary target, and it exists so Phase 4 can say",
  "which of the segmenter's false positives fell inside a replay. Measured over",
  "the annotated footage, replays are 7.6 percent of frames against 7.5 percent",
  "for rallies, so this is expected to be the largest single cause of false",
  "positives and the segmenter has no shot change signal to tell them apart.",
].join("");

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
        <h1 className="text-xl font-semibold tracking-tight">
          Not configured yet
        </h1>
        <p className="mt-4 text-sm text-ink-muted">
          Copy <code>frontend/.env.example</code> to{" "}
          <code>frontend/.env.local</code> and set{" "}
          <code>NEXT_PUBLIC_SUPABASE_URL</code> and{" "}
          <code>NEXT_PUBLIC_SUPABASE_ANON_KEY</code> from Supabase Settings, API.
        </p>
        <p className="mt-2 text-sm text-ink-faint">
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
        <Card pad="lg">
          <p className="cul-slug text-accent">Edgeball</p>
          <h1 className="mt-2 text-xl font-semibold tracking-tight">
            Sign in to label
          </h1>
          {sent ? (
            <p className="mt-4 text-sm text-ink-muted">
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
                className="min-w-0 flex-1 rounded-control border border-line-strong bg-surface-2 px-3 py-2 text-sm text-ink outline-none placeholder:text-ink-faint focus:border-accent"
              />
              <Button type="submit" variant="primary">
                Send link
              </Button>
            </form>
          )}
          {error && <p className="mt-4 text-sm text-alarm">{error}</p>}
        </Card>
      </Shell>
    );
  }

  if (active) {
    return (
      <div>
        <div className="flex items-center justify-between border-b border-line bg-surface-1 px-6 py-2 text-sm">
          <Button variant="ghost" size="sm" onClick={() => setActive(null)}>
            Back to sets
          </Button>
          {!active.frozen_at && (
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void freeze(active)}
            >
              Freeze this set
            </Button>
          )}
        </div>
        <LabelTool labelSet={active} videos={videos} />
      </div>
    );
  }

  return (
    <Shell>
      <div className="flex items-baseline justify-between gap-4">
        <div>
          <p className="cul-slug text-accent">Labeling</p>
          <h1 className="mt-2 text-xl font-semibold tracking-tight">
            Rally boundary label sets
          </h1>
        </div>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => void getSupabase().auth.signOut()}
        >
          Sign out
        </Button>
      </div>

      <div className="cul-netline mt-6 h-px w-full opacity-60" aria-hidden />

      {error && (
        <Card tone="alarm" className="mt-4 text-sm text-alarm">
          {error}
        </Card>
      )}

      {videos.length === 0 && (
        <Card tone="pending" className="mt-4 text-sm text-ink-muted">
          No videos are registered to you. Run{" "}
          <code>python fetch.py --only 01,03,10,301 --verify --register</code>{" "}
          in <code>backend/</code>, then{" "}
          <code>python scripts/prepare_labeling_media.py --all-fetched</code>.
        </Card>
      )}

      <ul className="mt-6 space-y-2">
        {sets.map((labelSet) => (
          <li key={labelSet.id}>
            <button
              onClick={() => setActive(labelSet)}
              className="w-full text-left"
            >
              <Card
                interactive
                pad="none"
                className="flex-row items-baseline justify-between px-4 py-3"
              >
                <span>
                  <span className="text-sm font-medium">{labelSet.name}</span>
                  <span className="ml-2 text-xs text-ink-faint">
                    {new Date(labelSet.created_at).toLocaleDateString()}
                  </span>
                </span>
                {labelSet.frozen_at ? (
                  <Badge size="sm">frozen</Badge>
                ) : (
                  <Badge size="sm" tone="accent">
                    open
                  </Badge>
                )}
              </Card>
            </button>
          </li>
        ))}
      </ul>

      <Card pad="none" className="mt-8 p-4">
        <h2 className="cul-slug text-ink-muted">New set</h2>
        <p className="mt-2 text-xs text-ink-faint">
          The protocol note is recorded at creation, because one written
          afterwards describes what was done rather than constraining it.
        </p>
        <div className="mt-3 flex gap-2">
          <input
            value={name}
            onChange={(event) => setName(event.target.value)}
            className="min-w-0 flex-1 rounded-control border border-line-strong bg-surface-2 px-3 py-2 text-sm text-ink outline-none focus:border-accent"
          />
          <Button variant="primary" onClick={() => void create()}>
            Create
          </Button>
        </div>
        <p className="mt-3 text-xs leading-relaxed text-ink-faint">
          {DEFAULT_PROTOCOL}
        </p>
      </Card>
    </Shell>
  );
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <main className="mx-auto min-h-screen max-w-3xl px-6 py-12">
      {children}
    </main>
  );
}
