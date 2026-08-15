"use client";

/**
 * `/dashboard/matches/[id]`. The video, its rallies, and where they sit.
 *
 * Next 16 makes `params` a Promise and removes the synchronous access that
 * worked in 15. `use()` unwraps it in a client component; the `PageProps` helper
 * comes from `next typegen` and types the route string itself.
 *
 * **Media never resolves to a source file from here.** The `<video>` element
 * cannot send an Authorization header, so the backend issues a short lived
 * ticket naming one video, and `api.mediaUrl` is the only way to a URL. What
 * comes back is the short keyframe interval copy rather than the source, which
 * is what makes seeking usable.
 */

import { use, useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";

import dynamic from "next/dynamic";

import { RallyTimeline } from "@/components/RallyTimeline";
import { TrajectoryLegend } from "@/components/TrajectoryScene";
import { SignIn } from "@/components/SignIn";
import {
  ApiError,
  api,
  type MatchDetail,
  type Rally,
  type TrajectorySet,
} from "@/lib/api";

// three.js and its loaders are large and only this section needs them, so they
// stay out of the initial bundle. ssr false because a WebGL canvas has nothing
// to render on the server.
const TrajectoryScene = dynamic(
  () => import("@/components/TrajectoryScene").then((m) => m.TrajectoryScene),
  { ssr: false },
);
import { useSession } from "@/lib/useSession";
import {
  describe as describeBasis,
  formatDuration,
  rallyDuration,
  type DurationBasis,
} from "@/lib/rally";

export default function MatchDetailPage(
  props: PageProps<"/dashboard/matches/[id]">,
) {
  const { id } = use(props.params);
  const { session, ready, configured } = useSession();

  const [detail, setDetail] = useState<MatchDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [selected, setSelected] = useState<Rally | null>(null);
  const [mediaUrl, setMediaUrl] = useState<string | null>(null);
  const [basis, setBasis] = useState<DurationBasis>("segmented");
  const [trajectories, setTrajectories] = useState<TrajectorySet | null>(null);
  const [selectedPath, setSelectedPath] = useState<string | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);

  const load = useCallback(async () => {
    if (!session) return;
    try {
      const [loaded, paths] = await Promise.all([
        api.getMatch(id),
        api.getTrajectories(id),
      ]);
      setDetail(loaded);
      setTrajectories(paths);
      setError(null);
    } catch (caught) {
      setError(
        caught instanceof ApiError ? caught.message : String(caught),
      );
    }
  }, [session, id]);

  useEffect(() => {
    const timer = setTimeout(() => void load(), 0);
    return () => clearTimeout(timer);
  }, [load]);

  // One ticket per selected video, not per rally. A ticket is a credential and
  // reissuing it on every click would be a round trip in the way of a seek.
  const selectedVideoId = selected?.video_id ?? null;
  useEffect(() => {
    let cancelled = false;
    if (!selectedVideoId) {
      setMediaUrl(null);
      return;
    }
    api
      .mediaUrl(selectedVideoId)
      .then((url) => {
        if (!cancelled) setMediaUrl(url);
      })
      .catch(() => {
        // A missing file is not an error worth breaking the page over: the
        // rallies and the timeline are still readable without the footage.
        if (!cancelled) setMediaUrl(null);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedVideoId]);

  // Seek to the rally's start once the element has the new source.
  useEffect(() => {
    const element = videoRef.current;
    if (!element || !selected?.fps) return;
    const seconds = selected.start_frame / selected.fps;
    const seek = () => {
      element.currentTime = seconds;
    };
    if (element.readyState >= 1) seek();
    else element.addEventListener("loadedmetadata", seek, { once: true });
  }, [selected, mediaUrl]);

  const ralliesByVideo = useMemo(() => {
    const map = new Map<string, Rally[]>();
    for (const rally of detail?.rallies ?? []) {
      const list = map.get(rally.video_id) ?? [];
      list.push(rally);
      map.set(rally.video_id, list);
    }
    return map;
  }, [detail]);

  if (!configured) {
    return (
      <div className="mx-auto max-w-md px-6 py-24 text-sm text-zinc-500">
        Supabase is not configured.
      </div>
    );
  }
  if (!ready && !session) return <div className="px-6 py-24" />;
  if (!session) return <SignIn title="Sign in to see this match" />;

  if (error) {
    return (
      <div className="mx-auto max-w-3xl px-6 py-24">
        <p className="rounded-lg bg-rose-50 px-4 py-3 text-sm text-rose-700 dark:bg-rose-950/40 dark:text-rose-400">
          {error}
        </p>
        <Link
          href="/dashboard/matches"
          className="mt-4 inline-block text-sm text-zinc-500 hover:text-zinc-900 dark:hover:text-zinc-100"
        >
          Back to matches
        </Link>
      </div>
    );
  }

  if (!detail) return <div className="px-6 py-24" />;

  return (
    <div className="mx-auto max-w-7xl px-4 py-10 sm:px-6">
      <Link
        href="/dashboard/matches"
        className="inline-flex items-center gap-1.5 text-sm text-zinc-500 transition-colors hover:text-zinc-900 dark:hover:text-zinc-100"
      >
        <ArrowLeft className="size-4" aria-hidden />
        Matches
      </Link>

      <header className="mt-4 flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            {detail.match.title}
          </h1>
          <p className="mt-1 text-sm text-zinc-500">
            {detail.match.video_count} videos · {detail.match.rally_count}{" "}
            rallies · {detail.match.bounce_count} bounces ·{" "}
            {detail.match.trajectory_count} trajectories
          </p>
        </div>

        <Link
          href={`/dashboard/matches/${id}/analytics`}
          className="rounded-lg border border-zinc-200 px-3 py-1.5 text-sm transition-colors hover:bg-zinc-50 dark:border-zinc-800 dark:hover:bg-zinc-900"
        >
          Analytics
        </Link>
      </header>

      <div className="mt-8 grid gap-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <div>
          <div className="overflow-hidden rounded-xl border border-zinc-200 bg-black dark:border-zinc-800">
            {mediaUrl ? (
              <video
                ref={videoRef}
                src={mediaUrl}
                controls
                className="aspect-video w-full"
              />
            ) : (
              <div className="grid aspect-video w-full place-items-center text-sm text-zinc-500">
                {selected
                  ? "No media on disk for this source."
                  : "Select a rally to load its footage."}
              </div>
            )}
          </div>

          <div className="mt-6 space-y-6">
            {detail.videos.map((video) => (
              <RallyTimeline
                key={video.id}
                video={video}
                rallies={ralliesByVideo.get(video.id) ?? []}
                selected={selected}
                onSelect={setSelected}
              />
            ))}
          </div>

          <section className="mt-10">
            <h2 className="text-sm font-semibold tracking-tight">
              Reconstructed paths
            </h2>
            <p className="mt-1 max-w-2xl text-[11px] leading-relaxed text-zinc-500">
              The 3D reconstruction, drawn over the table it was computed
              against, with nothing clipped away. Segments below the floor are
              drawn in the second colour rather than hidden: they are a measured
              property of the method, and a viewer that removed them would show
              clean arcs and claim more than the pipeline supports.
            </p>

            {trajectories ? (
              <>
                <div className="mt-4">
                  <TrajectoryScene
                    set={trajectories}
                    selected={selectedPath}
                    onSelect={setSelectedPath}
                  />
                </div>
                <TrajectoryLegend set={trajectories} />
              </>
            ) : (
              <p className="mt-4 rounded-xl border border-dashed border-zinc-200 px-4 py-8 text-center text-xs text-zinc-500 dark:border-zinc-800">
                Loading paths.
              </p>
            )}
          </section>
        </div>

        <aside>
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-sm font-semibold tracking-tight">Rallies</h2>
            <button
              type="button"
              onClick={() =>
                setBasis(basis === "segmented" ? "rules_correct" : "segmented")
              }
              className="rounded-lg border border-zinc-200 px-2 py-1 text-[11px] text-zinc-500 transition-colors hover:bg-zinc-50 dark:border-zinc-800 dark:hover:bg-zinc-900"
            >
              {basis === "segmented" ? "As segmented" : "Rules correct"}
            </button>
          </div>
          {/* The basis is always stated. A duration that silently switches
              definition is the thing this label exists to prevent. */}
          <p className="mt-1 text-[11px] leading-relaxed text-zinc-500">
            {describeBasis(basis)}
          </p>

          <ul className="mt-3 max-h-[32rem] divide-y divide-zinc-100 overflow-y-auto rounded-xl border border-zinc-200 dark:divide-zinc-900 dark:border-zinc-800">
            {detail.rallies.map((rally) => (
              <li key={rally.id}>
                <button
                  type="button"
                  onClick={() => setSelected(rally)}
                  className={`flex w-full items-baseline justify-between gap-3 px-3 py-2 text-left text-sm transition-colors ${
                    selected?.id === rally.id
                      ? "bg-zinc-100 dark:bg-zinc-900"
                      : "hover:bg-zinc-50 dark:hover:bg-zinc-900/50"
                  }`}
                >
                  <span className="font-mono text-xs text-zinc-500">
                    {rally.source_ref} · {rally.start_frame}
                  </span>
                  <span className="font-mono text-xs tabular-nums">
                    {formatDuration(rallyDuration(rally.duration_s, basis))}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        </aside>
      </div>
    </div>
  );
}
