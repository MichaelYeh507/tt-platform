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
import { VideoStage } from "@/components/VideoStage";
import { SignIn } from "@/components/SignIn";
import {
  Button,
  Card,
  PageShell,
  SectionHeading,
  Stat,
} from "@/components/ui";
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
import { cn } from "@/lib/cn";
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
  // Lifted out of the video so the 3D scene can be cut at the same playhead.
  // Updated at about 12 Hz by the overlay rather than per frame.
  const [currentFrame, setCurrentFrame] = useState(0);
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

  // The overlay draws only inside a produced rally, so it needs every span on
  // the loaded video rather than just the one that was clicked: a viewer who
  // keeps playing runs into the next rally, and the overlay should come back.
  const spansForSelectedVideo = useMemo(
    () =>
      (selectedVideoId ? (ralliesByVideo.get(selectedVideoId) ?? []) : []).map(
        (rally) => ({
          start_frame: rally.start_frame,
          end_frame: rally.end_frame,
        }),
      ),
    [ralliesByVideo, selectedVideoId],
  );

  if (!configured) {
    return (
      <PageShell className="max-w-md text-sm text-ink-faint">
        Supabase is not configured.
      </PageShell>
    );
  }
  if (!ready && !session) return <div className="px-6 py-24" />;
  if (!session) return <SignIn title="Sign in to see this match" />;

  if (error) {
    return (
      <PageShell className="max-w-3xl">
        <Card tone="alarm" className="text-sm text-alarm">
          {error}
        </Card>
        <Button asChild variant="ghost" size="sm" className="mt-4">
          <Link href="/dashboard/matches">Back to matches</Link>
        </Button>
      </PageShell>
    );
  }

  if (!detail) return <div className="px-6 py-24" />;

  return (
    <PageShell wide>
      <Button asChild variant="ghost" size="sm" className="-ml-2">
        <Link href="/dashboard/matches">
          <ArrowLeft className="size-4" aria-hidden />
          Matches
        </Link>
      </Button>

      <SectionHeading
        level="h1"
        className="mt-4"
        title={detail.match.title}
        actions={
          <Button asChild variant="secondary" size="md">
            <Link href={`/dashboard/matches/${id}/analytics`}>Analytics</Link>
          </Button>
        }
      />
      <div className="mt-6 grid gap-8 lg:grid-cols-[minmax(0,2.4fr)_minmax(0,1fr)]">
        <div className="min-w-0">
          <VideoStage
            mediaUrl={mediaUrl}
            videoId={selectedVideoId}
            fps={selected?.fps ?? 50}
            selected={selected}
            spans={spansForSelectedVideo}
            videoRef={videoRef}
            onFrameChange={setCurrentFrame}
          />

          <div className="mt-8 space-y-6">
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
            <SectionHeading
              title="Reconstructed paths"
              note={
                selected
                  ? "The path for the selected rally, cut at the frame playing above rather than drawn all at once. The head of the line is the position reconstructed for the frame on screen, so scrubbing the video moves it. Segments below the floor are drawn in the second colour rather than hidden: they are a measured property of the method, and a viewer that removed them would show clean arcs and claim more than the pipeline supports."
                  : "Every reconstructed path in this match at once. Select a rally above to follow one along with the footage. Segments below the floor are drawn in the second colour rather than hidden: they are a measured property of the method, and a viewer that removed them would show clean arcs and claim more than the pipeline supports."
              }
            />

            {trajectories ? (
              <>
                <div className="mt-4">
                  <TrajectoryScene
                    set={trajectories}
                    selected={selectedPath}
                    onSelect={setSelectedPath}
                    followRallyId={selected?.id ?? null}
                    throughFrame={currentFrame}
                  />
                </div>
                <TrajectoryLegend
                  set={trajectories}
                  focusRallyId={selected?.id ?? null}
                />
              </>
            ) : (
              <Card tone="pending" pad="lg" className="mt-4 items-center">
                <span className="text-xs text-ink-faint">Loading paths.</span>
              </Card>
            )}
          </section>
        </div>

        <aside className="min-w-0">
          {/* What this match holds, where the eye lands first. Counts, not
              rates: nothing here is divided by anything. */}
          <Card pad="md" className="mb-6 grid grid-cols-2 gap-x-4 gap-y-5">
            <Stat label="Videos" value={detail.match.video_count} />
            <Stat label="Rallies" value={detail.match.rally_count} />
            <Stat label="Bounces" value={detail.match.bounce_count} />
            <Stat label="Trajectories" value={detail.match.trajectory_count} />
          </Card>

          <SectionHeading
            title="Rallies"
            /* The basis is always stated. A duration that silently switches
               definition is the thing this label exists to prevent. */
            note={describeBasis(basis)}
            actions={
              <Button
                type="button"
                size="sm"
                variant="secondary"
                onClick={() =>
                  setBasis(basis === "segmented" ? "rules_correct" : "segmented")
                }
              >
                {basis === "segmented" ? "As segmented" : "Rules correct"}
              </Button>
            }
          />

          <Card pad="none" className="mt-3 overflow-hidden">
            <ul className="max-h-[36rem] divide-y divide-line overflow-y-auto">
              {detail.rallies.map((rally) => (
                <li key={rally.id}>
                  <button
                    type="button"
                    onClick={() => setSelected(rally)}
                    className={cn(
                      "flex w-full items-baseline justify-between gap-3 px-3 py-2 text-left text-sm transition-colors",
                      selected?.id === rally.id
                        ? "bg-accent-soft text-accent"
                        : "hover:bg-fill",
                    )}
                  >
                    <span className="font-mono text-xs text-ink-faint">
                      {rally.source_ref} · {rally.start_frame}
                    </span>
                    <span className="font-mono text-xs tabular-nums text-ink">
                      {formatDuration(rallyDuration(rally.duration_s, basis))}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </Card>
        </aside>
      </div>
    </PageShell>
  );
}
