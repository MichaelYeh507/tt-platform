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
import { BounceMapPanel } from "@/components/BounceMapPanel";
import { ClaimCard } from "@/components/Claim";
import type { Claim } from "@/lib/claim";
import {
  AmbientBackdrop,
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
import { useBallTrack } from "@/lib/useBallTrack";
import { useSession } from "@/lib/useSession";
import {
  describe as describeBasis,
  formatDuration,
  rallyDuration,
  type DurationBasis,
} from "@/lib/rally";

/** A rail panel: slug header on glass, per the V3 comp. Presentational. */
function RailCard({
  title,
  note,
  children,
  gated = false,
}: {
  title: string;
  note?: string;
  children: React.ReactNode;
  gated?: boolean;
}) {
  return (
    <div className={cn("mat-panel rounded-card p-4", gated && "mat-panel--gated")}>
      <div className="flex items-baseline justify-between gap-3">
        <span className="cul-slug text-ink-muted">{title}</span>
        {note && <span className="cul-slug text-ink-faint">{note}</span>}
      </div>
      <div className="mt-3">{children}</div>
    </div>
  );
}

/**
 * Rally durations as selectable bars, heights proportional to duration under
 * the stated basis. Durations are values with units, not rates, so no
 * denominator applies; the basis label is the honesty this chart owes.
 */
function DurationChart({
  rallies,
  selectedId,
  basis,
  onSelect,
}: {
  rallies: Rally[];
  selectedId: string | null;
  basis: DurationBasis;
  onSelect: (rally: Rally) => void;
}) {
  const longest = Math.max(
    ...rallies.map((r) => rallyDuration(r.duration_s, basis) ?? 0),
    0.001,
  );
  // Hairline gaps, not gap-1: a match carries up to 129 rallies, and 128
  // four-pixel gaps are wider than the card, which rendered every bar at
  // zero width and the chart as empty. Seen live on the Fan Zhendong match.
  return (
    <div className="flex h-24 items-end gap-px">
      {rallies.map((rally) => {
        // A rally can carry no duration under a basis; it draws at the
        // floor height rather than vanishing from the strip.
        const seconds = rallyDuration(rally.duration_s, basis) ?? 0;
        const active = rally.id === selectedId;
        return (
          <button
            key={rally.id}
            type="button"
            onClick={() => onSelect(rally)}
            title={`${rally.source_ref} · ${formatDuration(seconds)}`}
            className="group flex h-full flex-1 items-end"
          >
            <span
              className={cn(
                "block w-full rounded-t-sm transition-colors",
                // Accent-tinted at rest rather than a hairline grey, which
                // on the dark ground read as an empty card.
                active
                  ? "bg-accent shadow-[0_0_10px_-1px_var(--accent)]"
                  : "bg-accent/30 group-hover:bg-accent/55",
              )}
              style={{ height: `${8 + (seconds / longest) * 88}%` }}
            />
          </button>
        );
      })}
    </div>
  );
}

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
  // The illustrative fit mode, off by default and never remembered across
  // loads: the measured view is the view, and the fabricated one is a state
  // a viewer chooses each time. Owner amendment in PROJECT-STATE, 2026-08-15.
  const [illustrative, setIllustrative] = useState(false);
  // Auto advance through rallies during playback. Opt in, off by default:
  // the viewer who wants continuous watching turns it on, and nobody gets
  // their playhead moved by a feature they never asked for.
  const [autoAdvance, setAutoAdvance] = useState(false);
  // The ball overlay toggle, lifted here because the 3D trace follows it:
  // overlay off means the trace stops too, so the two views always agree
  // about whether detector output is on screen.
  const [showOverlay, setShowOverlay] = useState(true);
  // The reconstruction section, collapsed by default per the owner's port
  // decision 2026-08-16: present and one click away, never deleted, but not
  // the first thing a viewer scrolls into.
  const [showReconstruction, setShowReconstruction] = useState(false);
  // Lifted out of the video so the 3D scene can be cut at the same playhead.
  // Updated at about 12 Hz by the overlay rather than per frame.
  const [currentFrame, setCurrentFrame] = useState(0);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  // The 2D ball track window, lifted here so the overlay and the table plane
  // trace read the same chunk from one cache instead of fetching it twice.
  const { track: ballTrack, loading: ballTrackLoading } = useBallTrack(
    selected?.video_id ?? null,
    currentFrame,
  );

  // The rail's two claim cards, per the V3 comp: the measured detection rate
  // and the gated stroke metric, both through ClaimCard so the card contract
  // is the component's rather than this page's to get right.
  const [railClaims, setRailClaims] = useState<Claim[]>([]);

  const load = useCallback(async () => {
    if (!session) return;
    try {
      const [loaded, paths, headline] = await Promise.all([
        api.getMatch(id),
        api.getTrajectories(id),
        api.headlineClaims(),
      ]);
      setDetail(loaded);
      setTrajectories(paths);
      setRailClaims(
        headline.filter((claim) =>
          ["ball_detection_rate", "stroke_side_accuracy"].includes(
            claim.metric,
          ),
        ),
      );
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
  // Which video the current mediaUrl belongs to. The seek effect must not
  // act while the element still holds the previous video's source, or a
  // cross video auto advance seeks (and consumes its resume flag) in the
  // wrong footage.
  const mediaVideoIdRef = useRef<string | null>(null);
  useEffect(() => {
    let cancelled = false;
    if (!selectedVideoId) {
      mediaVideoIdRef.current = null;
      setMediaUrl(null);
      return;
    }
    api
      .mediaUrl(selectedVideoId)
      .then((url) => {
        if (!cancelled) {
          mediaVideoIdRef.current = selectedVideoId;
          setMediaUrl(url);
        }
      })
      .catch(() => {
        // A missing file is not an error worth breaking the page over: the
        // rallies and the timeline are still readable without the footage.
        if (!cancelled) {
          mediaVideoIdRef.current = null;
          setMediaUrl(null);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [selectedVideoId]);

  // Seek to the rally's start once the element has the new source. When the
  // selection came from auto advance rather than a click, playback resumes
  // by itself, because the viewer was watching and the next rally is what
  // watching means; a clicked selection keeps the old behaviour of seeking
  // paused-or-playing as the element already was.
  const autoAdvancedRef = useRef(false);
  useEffect(() => {
    const element = videoRef.current;
    if (!element || !selected?.fps) return;
    // Wait for the element to hold the right video before seeking in it.
    if (mediaVideoIdRef.current !== selected.video_id) return;
    const seconds = selected.start_frame / selected.fps;
    const seek = () => {
      element.currentTime = seconds;
      if (autoAdvancedRef.current) {
        autoAdvancedRef.current = false;
        void element.play().catch(() => {
          // Autoplay refusal is the browser's call; the seek still landed.
        });
      }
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

  // Every rally in watch order: the videos as the page lists them, each
  // video's rallies by start frame. This is the order auto advance walks.
  const orderedRallies = useMemo(
    () =>
      (detail?.videos ?? []).flatMap((video) =>
        (ralliesByVideo.get(video.id) ?? [])
          .slice()
          .sort((a, b) => a.start_frame - b.start_frame),
      ),
    [detail, ralliesByVideo],
  );

  // Auto advance: when playback runs a little past the selected rally's end,
  // move to the next rally by itself, across videos included (the media url
  // effect above handles the source switch and the seek effect resumes
  // play). Only while actually playing: a scrub past the end is the viewer
  // going somewhere on purpose, and yanking the playhead from under a scrub
  // is worse than doing nothing.
  useEffect(() => {
    if (!autoAdvance || !selected) return;
    const element = videoRef.current;
    if (!element || element.paused) return;
    const grace = Math.round((selected.fps ?? 50) * 0.5);
    if (currentFrame <= selected.end_frame + grace) return;
    const at = orderedRallies.findIndex((rally) => rally.id === selected.id);
    const next = at >= 0 ? orderedRallies[at + 1] : undefined;
    if (next) {
      autoAdvancedRef.current = true;
      setSelected(next);
    }
  }, [autoAdvance, currentFrame, selected, orderedRallies]);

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
      {/* Under the Lights: the whole page sits on the ambient arena ground,
          dimmed because everything below the stage is data dense. */}
      <AmbientBackdrop strength="dim" />

      {/* V3 Stage and Rail: slim header, the stage carries the title plate. */}
      <div className="flex items-center justify-between gap-4">
        <Button asChild variant="ghost" size="sm" className="-ml-2">
          <Link href="/dashboard/matches">
            <ArrowLeft className="size-4" aria-hidden />
            Matches
          </Link>
        </Button>
        <h1 className="sr-only">{detail.match.title}</h1>
        <Button asChild variant="secondary" size="sm">
          <Link href={`/dashboard/matches/${id}/analytics`}>Analytics</Link>
        </Button>
      </div>

      <div className="mt-4 grid gap-5 lg:grid-cols-[minmax(0,1.9fr)_minmax(0,1fr)]">
        <div className="min-w-0">
          <VideoStage
            mediaUrl={mediaUrl}
            videoId={selectedVideoId}
            fps={selected?.fps ?? 50}
            selected={selected}
            spans={spansForSelectedVideo}
            videoRef={videoRef}
            onFrameChange={setCurrentFrame}
            autoAdvance={autoAdvance}
            onAutoAdvanceChange={setAutoAdvance}
            track={ballTrack}
            trackLoading={ballTrackLoading}
            showOverlay={showOverlay}
            onShowOverlayChange={setShowOverlay}
            title={detail.match.title}
            subtitle={`${detail.match.video_count} videos · ${detail.match.rally_count} rallies`}
          />

          <div className="cul-netline mt-8 h-px w-full opacity-60" aria-hidden />
          <div className="mt-4 space-y-6">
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
                showReconstruction
                  ? selected
                    ? "The path for the selected rally, cut at the frame playing above rather than drawn all at once. The head of the line is the position reconstructed for the frame on screen, so scrubbing the video moves it. Segments below the floor are drawn in the second colour rather than hidden: they are a measured property of the method, and a viewer that removed them would show clean arcs and claim more than the pipeline supports."
                    : "Every reconstructed path in this match at once. Select a rally above to follow one along with the footage. Segments below the floor are drawn in the second colour rather than hidden: they are a measured property of the method, and a viewer that removed them would show clean arcs and claim more than the pipeline supports."
                  : "Collapsed by default. The 3D reconstruction draws its errors rather than hiding them, which is the point of it and also why it is not the first thing on the page."
              }
              actions={
                <Button
                  variant="outline"
                  size="sm"
                  aria-expanded={showReconstruction}
                  onClick={() => setShowReconstruction((v) => !v)}
                >
                  {showReconstruction ? "Collapse" : "Show"}
                </Button>
              }
            />

            {showReconstruction && trajectories ? (
              <>
                <div className="mt-4 flex justify-end">
                  {/* The toggle wears the caution colour because what it turns
                      on is fabricated: quadratic fits drawn for display. The
                      measured view is the default and the mode resets on every
                      load. */}
                  <Button
                    variant="outline"
                    size="sm"
                    aria-pressed={illustrative}
                    onClick={() => setIllustrative((v) => !v)}
                    className={cn(
                      illustrative &&
                        "border-caution/50 bg-caution-soft text-caution hover:border-caution hover:text-caution",
                    )}
                  >
                    {illustrative
                      ? "Illustrative trace on"
                      : "Illustrative trace off"}
                  </Button>
                </div>
                <div className="mt-2">
                  <TrajectoryScene
                    set={trajectories}
                    selected={selectedPath}
                    onSelect={setSelectedPath}
                    followRallyId={selected?.id ?? null}
                    throughFrame={currentFrame}
                    illustrative={illustrative}
                    videoRef={videoRef}
                    fps={selected?.fps ?? 50}
                    track2d={showOverlay ? ballTrack : null}
                    spans={spansForSelectedVideo}
                  />
                </div>
                <TrajectoryLegend
                  set={trajectories}
                  focusRallyId={selected?.id ?? null}
                  illustrative={illustrative}
                  projected={!!ballTrack?.homography && !!selected}
                />
              </>
            ) : showReconstruction ? (
              <Card tone="pending" pad="lg" className="mt-4 items-center">
                <span className="text-xs text-ink-faint">Loading paths.</span>
              </Card>
            ) : null}
          </section>
        </div>

        <aside className="flex min-w-0 flex-col gap-4">
          {/* The rail, per the V3 comp: what a competitor fills with invented
              numbers, filled with what the database holds. Counts first,
              never divided. */}
          <Card pad="md" className="grid grid-cols-4 gap-3">
            <Stat label="Videos" value={detail.match.video_count} />
            <Stat label="Rallies" value={detail.match.rally_count} />
            <Stat label="Bounces" value={detail.match.bounce_count} />
            <Stat label="3D paths" value={detail.match.trajectory_count} />
          </Card>

          <RailCard
            title="Rally durations"
            note={
              (selected
                ? `#${String(
                    orderedRallies.findIndex((r) => r.id === selected.id) + 1,
                  ).padStart(2, "0")} selected · `
                : "") +
              (basis === "segmented" ? "as segmented" : "rules correct")
            }
          >
            <DurationChart
              rallies={orderedRallies}
              selectedId={selected?.id ?? null}
              basis={basis}
              onSelect={setSelected}
            />
          </RailCard>

          <RailCard title="Bounce placement" note="table metres, this match">
            {trajectories ? (
              <BounceMapPanel
                set={trajectories}
                focusRallyId={selected?.id ?? null}
                bare
              />
            ) : (
              <span className="text-xs text-ink-faint">Loading placements.</span>
            )}
          </RailCard>

          {/* One measured claim and one gated one, both through ClaimCard so
              the four-slot contract is the component's to enforce. The gated
              card is the rail saying what it has not measured, which is the
              product's whole argument. */}
          {railClaims.map((claim) => (
            <ClaimCard key={claim.metric} claim={claim} />
          ))}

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
