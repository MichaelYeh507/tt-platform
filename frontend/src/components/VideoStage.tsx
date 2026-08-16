"use client";

/**
 * The footage, the overlay on it, and the readout that travels with playback.
 *
 * The video is the hero of the match page, which is what the design review of
 * 2026-08-14 said it was not. Everything here is in service of that: the frame
 * is full bleed inside its panel, the chrome sits on a scrim over the picture
 * rather than in a bar beside it, and the readout is a strip under the frame
 * that changes as the video plays.
 *
 * **The readout is where the honesty about the overlay lives.** Three things it
 * says that a prettier version would leave out:
 *
 *   - whether *this* frame carries a detection, because when the marker
 *     disappears the viewer is owed the difference between "the detector missed
 *     it" and "the overlay is broken";
 *   - the two coverage counts, side by side and never divided, because their
 *     ratio reads as `ball_detection_rate`, which asks whether a detected
 *     position is *correct*, needs 500 labeled frames and has none;
 *   - how many detect runs the window came from, since several videos carry
 *     overlapping jobs and the overlay silently picks the newest.
 */

import { useCallback, useEffect, useRef, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  Circle,
  CircleDot,
  Crosshair,
  Layers,
  ListVideo,
  Pause,
  PauseCircle,
  PersonStanding,
  Play,
  SkipBack,
  SkipForward,
} from "lucide-react";

import { BallOverlay, type OverlayFrameState } from "@/components/BallOverlay";
import { Badge, Button } from "@/components/ui";
import type { BallTrack, Rally } from "@/lib/api";
import { PLAYERS_DRAWN, adjacentSpan, type Span } from "@/lib/overlay";
import { formatTimecode, frameToTime } from "@/lib/frames";
import { usePoseTrack } from "@/lib/usePoseTrack";

function Readout({
  label,
  children,
  tone = "normal",
}: {
  label: string;
  children: React.ReactNode;
  tone?: "normal" | "quiet";
}) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5">
      <span className="text-[10px] font-medium uppercase tracking-wide text-ink-faint">
        {label}
      </span>
      <span
        className={`truncate font-mono text-xs tabular-nums ${
          tone === "quiet" ? "text-ink-faint" : "text-ink"
        }`}
      >
        {children}
      </span>
    </div>
  );
}

export function VideoStage({
  mediaUrl,
  videoId,
  fps,
  selected,
  spans,
  videoRef,
  onFrameChange,
  autoAdvance = false,
  onAutoAdvanceChange,
  track,
  trackLoading,
  showOverlay,
  onShowOverlayChange,
  title,
  subtitle,
}: {
  mediaUrl: string | null;
  videoId: string | null;
  fps: number;
  selected: Rally | null;
  /** Produced rally spans for the loaded video. The overlay draws inside one. */
  spans: Span[];
  videoRef: React.RefObject<HTMLVideoElement | null>;
  /** Lifted so the 3D scene can follow the same playhead. Throttled. */
  onFrameChange?: (frame: number) => void;
  /**
   * Auto advance through rallies during playback. Owned by the page, which
   * runs the advance; this bar only shows the toggle in the chip group where
   * the V3 canvas design left the slot for it. Off by default there.
   */
  autoAdvance?: boolean;
  onAutoAdvanceChange?: (on: boolean) => void;
  /**
   * The 2D track window, fetched by the page and shared with the 3D scene's
   * table plane trace, so one cache serves both consumers.
   */
  track: BallTrack | null;
  trackLoading: boolean;
  /**
   * The ball overlay toggle, owned by the page since 2026-08-15 because the
   * 3D scene's trace follows it: the trace runs only while the on-screen
   * overlay runs, so the two views always agree about whether the detector's
   * output is being drawn.
   */
  showOverlay: boolean;
  onShowOverlayChange: (on: boolean) => void;
  /** V3 Stage and Rail: the title plate floats on the footage itself. */
  title?: string;
  subtitle?: string;
}) {
  const [state, setState] = useState<OverlayFrameState>({
    frame: 0,
    hasPoint: false,
    bouncesInView: 0,
    insideRally: false,
    stepPx: null,
    peopleOnFrame: 0,
  });
  const [showSkeleton, setShowSkeleton] = useState(true);
  const loading = trackLoading;
  const { track: poseTrack } = usePoseTrack(videoId, state.frame, showSkeleton);

  // The callback identity has to be stable or the draw loop tears down and
  // rebuilds on every report, which is a subscription churn at 12 Hz.
  const onFrame = useCallback(
    (next: OverlayFrameState) => {
      setState((previous) =>
        previous.frame === next.frame
          && previous.hasPoint === next.hasPoint
          && previous.bouncesInView === next.bouncesInView
          && previous.insideRally === next.insideRally
          && previous.stepPx === next.stepPx
          && previous.peopleOnFrame === next.peopleOnFrame
          ? previous
          : next,
      );
      onFrameChange?.(next.frame);
    },
    [onFrameChange],
  );

  const containerRef = useRef<HTMLDivElement | null>(null);

  // Whether the element is playing, mirrored into state so the transport bar's
  // play button can show which of its two actions a click will take.
  const [paused, setPaused] = useState(true);
  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    const onPlay = () => setPaused(false);
    const onPause = () => setPaused(true);
    setPaused(video.paused);
    video.addEventListener("play", onPlay);
    video.addEventListener("pause", onPause);
    return () => {
      video.removeEventListener("play", onPlay);
      video.removeEventListener("pause", onPause);
    };
  }, [videoRef, mediaUrl]);

  // One implementation each, shared by the keys and the transport buttons, so
  // the two ways of stepping cannot drift apart.
  const step = useCallback(
    (frames: number) => {
      const video = videoRef.current;
      if (!video) return;
      video.pause();
      video.currentTime = Math.max(0, frameToTime(state.frame + frames, fps));
    },
    [videoRef, fps, state.frame],
  );

  const seekToSpan = useCallback(
    (direction: 1 | -1) => {
      const video = videoRef.current;
      if (!video) return;
      const span = adjacentSpan(spans, state.frame, direction);
      if (span) {
        video.pause();
        video.currentTime = frameToTime(span.start_frame, fps);
      }
    },
    [videoRef, spans, fps, state.frame],
  );

  const togglePlay = useCallback(() => {
    const video = videoRef.current;
    if (!video) return;
    if (video.paused) void video.play();
    else video.pause();
  }, [videoRef]);

  /**
   * The same keys the labeling tool uses, because a person who has learned one
   * surface of this product should not have to learn a second vocabulary for
   * the other. `[` and `]` step between rallies here where they step between
   * marks there, which is the same idea applied to what this page holds.
   *
   * Bound to the window rather than to the video element: the element only has
   * focus after a click, and an analyst who has just scrolled expects the keys
   * to work. An input or textarea having focus hands the keys back.
   */
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const video = videoRef.current;
      if (!video) return;
      if (event.metaKey || event.ctrlKey || event.altKey) return;
      const target = event.target as HTMLElement | null;
      const tag = target?.tagName?.toLowerCase();
      if (tag === "input" || tag === "textarea" || target?.isContentEditable) {
        return;
      }

      switch (event.key.toLowerCase()) {
        case " ":
          event.preventDefault();
          togglePlay();
          break;
        case "j":
          event.preventDefault();
          video.playbackRate = 1;
          step(-Math.round(fps / 2));
          break;
        case "l":
          event.preventDefault();
          video.playbackRate = 1;
          step(Math.round(fps / 2));
          break;
        case ",":
          event.preventDefault();
          step(event.shiftKey ? -10 : -1);
          break;
        case ".":
          event.preventDefault();
          step(event.shiftKey ? 10 : 1);
          break;
        case "arrowleft":
          event.preventDefault();
          step(-Math.round(fps * (event.shiftKey ? 5 : 1)));
          break;
        case "arrowright":
          event.preventDefault();
          step(Math.round(fps * (event.shiftKey ? 5 : 1)));
          break;
        case "[":
          event.preventDefault();
          seekToSpan(-1);
          break;
        case "]":
          event.preventDefault();
          seekToSpan(1);
          break;
        case "o":
          event.preventDefault();
          onShowOverlayChange(!showOverlay);
          break;
        case "k":
          event.preventDefault();
          setShowSkeleton((on) => !on);
          break;
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [videoRef, fps, step, seekToSpan, togglePlay, showOverlay, onShowOverlayChange]);

  return (
    <div className="relative">
      {/* The stage: footage in its own rounded frame, chrome floating on it,
          the console overlapping its lower edge as broadcast glass. Ported
          from the approved Under the Lights comp; every control and readout
          is the same element it was, restyled. */}
      <div
        ref={containerRef}
        className="relative aspect-video w-full overflow-hidden rounded-panel border border-line bg-black shadow-e3"
      >
        {mediaUrl ? (
          <>
            <video
              ref={videoRef}
              src={mediaUrl}
              controls
              playsInline
              className="size-full object-contain"
            />
            <BallOverlay
              videoRef={videoRef}
              track={track}
              poses={poseTrack}
              spans={spans}
              fps={fps}
              enabled={showOverlay}
              showSkeleton={showSkeleton}
              onFrame={onFrame}
            />

            {/* Chrome on a scrim over the picture, so nothing steals space from
                the frame itself. Pointer events are off on the scrim and back
                on for the control, or the video's own controls stop working. */}
            <div className="pointer-events-none absolute inset-x-0 top-0 flex items-start justify-between gap-3 bg-gradient-to-b from-black/70 to-transparent p-3">
              {/* The title plate, on the footage the way V3 floats it. */}
              {title ? (
                <div className="mat-panel rounded-card px-4 py-2.5">
                  <div className="flex items-center gap-2.5">
                    <span className="cul-slug text-accent">Match</span>
                    {subtitle && (
                      <span className="cul-slug text-ink-faint">{subtitle}</span>
                    )}
                  </div>
                  <div className="mt-0.5 font-medium tracking-tight text-ink">
                    {title}
                  </div>
                </div>
              ) : (
                <span aria-hidden />
              )}
              <div className="flex flex-wrap items-center justify-end gap-1.5">
                <Badge tone="mono" size="sm">
                  frame {state.frame.toLocaleString()}
                </Badge>
                <Badge tone="mono" size="sm">
                  {formatTimecode(state.frame / fps)}
                </Badge>
                {showOverlay && !state.insideRally && (
                  <Badge
                    tone="neutral"
                    size="sm"
                    title="The playhead is not inside a rally the segmenter produced. The detector still reports a position here, because it never declines to answer, so drawing it would put a ball on a crowd shot."
                  >
                    <PauseCircle className="size-3" aria-hidden />
                    between points
                  </Badge>
                )}
                {showOverlay
                  && state.insideRally
                  && (state.hasPoint ? (
                    <Badge tone="accent" size="sm">
                      <CircleDot className="size-3" aria-hidden />
                      detector position
                    </Badge>
                  ) : (
                    <Badge
                      tone="neutral"
                      size="sm"
                      title="No detect job covered this frame. Measured 2026-08-14: every frame a detect job processed carries a position, so a gap is unprocessed footage rather than a lost ball."
                    >
                      <Circle className="size-3" aria-hidden />
                      not processed
                    </Badge>
                  ))}
              </div>
            </div>
          </>
        ) : (
          <div className="grid size-full place-items-center text-sm text-ink-faint">
            {selected
              ? "No media on disk for this source."
              : "Select a rally to load its footage."}
          </div>
        )}
      </div>

      {/* The console: transport, toggles and readouts on one plate of glass,
          overlapping the stage's lower edge. Every control here is a keyboard
          action made visible, calling the same function the key calls; the
          title on each button teaches the key it mirrors. */}
      {mediaUrl && (
        <div className="relative z-10 -mt-7 flex justify-center px-4">
          <div className="mat-panel flex flex-wrap items-center justify-center gap-x-4 gap-y-2 rounded-panel px-5 py-3">
          <Button
            type="button"
            size="sm"
            variant="ghost"
            title="Previous rally  ["
            aria-label="Previous rally"
            onClick={() => seekToSpan(-1)}
          >
            <SkipBack className="size-3.5" aria-hidden />
          </Button>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            title="Back 10 frames  shift+,"
            aria-label="Back 10 frames"
            onClick={() => step(-10)}
          >
            <ChevronsLeft className="size-3.5" aria-hidden />
          </Button>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            title="Back one frame  ,"
            aria-label="Back one frame"
            onClick={() => step(-1)}
          >
            <ChevronLeft className="size-3.5" aria-hidden />
          </Button>
          <Button
            type="button"
            size="sm"
            variant="secondary"
            title="Play or pause  space"
            aria-label={paused ? "Play" : "Pause"}
            onClick={togglePlay}
            className="mx-1"
          >
            {paused ? (
              <Play className="size-4" aria-hidden />
            ) : (
              <Pause className="size-4" aria-hidden />
            )}
          </Button>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            title="Forward one frame  ."
            aria-label="Forward one frame"
            onClick={() => step(1)}
          >
            <ChevronRight className="size-3.5" aria-hidden />
          </Button>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            title="Forward 10 frames  shift+."
            aria-label="Forward 10 frames"
            onClick={() => step(10)}
          >
            <ChevronsRight className="size-3.5" aria-hidden />
          </Button>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            title="Next rally  ]"
            aria-label="Next rally"
            onClick={() => seekToSpan(1)}
          >
            <SkipForward className="size-3.5" aria-hidden />
          </Button>

          <span aria-hidden className="mx-2 h-4 w-px bg-line" />

          <Button
            type="button"
            size="sm"
            variant={showOverlay ? "active" : "secondary"}
            aria-pressed={showOverlay}
            title="Ball overlay  O"
            onClick={() => onShowOverlayChange(!showOverlay)}
          >
            <Crosshair className="size-3" aria-hidden />
            Overlay
          </Button>
          <Button
            type="button"
            size="sm"
            variant={showSkeleton ? "active" : "secondary"}
            aria-pressed={showSkeleton}
            title="Player skeletons  K"
            onClick={() => setShowSkeleton(!showSkeleton)}
          >
            <PersonStanding className="size-3.5" aria-hidden />
            Skeleton
          </Button>
          {onAutoAdvanceChange && (
            <Button
              type="button"
              size="sm"
              variant={autoAdvance ? "active" : "secondary"}
              aria-pressed={autoAdvance}
              title="Jump to the next rally when this one ends during playback"
              onClick={() => onAutoAdvanceChange(!autoAdvance)}
            >
              <ListVideo className="size-3.5" aria-hidden />
              Auto-play rallies
            </Button>
          )}

          <span aria-hidden className="mx-1 hidden h-4 w-px bg-line lg:block" />

          {/* The strip. Counts, never a rate, on the same glass. */}
          <div className="flex flex-wrap items-center gap-x-5 gap-y-2">
        <Readout label="Rally">
          {selected ? `${selected.source_ref} · ${selected.start_frame}` : "none"}
        </Readout>
        <Readout label="Moved since last frame" tone={state.stepPx === null ? "quiet" : "normal"}>
          {state.insideRally && state.stepPx !== null
            ? `${state.stepPx.toFixed(0)} px`
            : "-"}
        </Readout>
        <Readout label="Detected in window" tone="quiet">
          {track
            ? `${track.n_frames_with_a_point.toLocaleString()} of ${track.n_frames_requested.toLocaleString()} frames`
            : loading
              ? "loading"
              : "no window"}
        </Readout>
        <Readout label="Detect runs" tone="quiet">
          {track ? (
            <span className="inline-flex items-center gap-1">
              <Layers className="size-3" aria-hidden />
              {track.n_jobs}
              {track.n_jobs > 1 && " (newest wins)"}
            </span>
          ) : (
            "-"
          )}
        </Readout>
        {/* Counts, never divided, same as the detection pair above. The
            skeleton layer draws only the players (the largest figures), so
            when the model found more, the readout says so rather than
            letting the filter pass as the detection. */}
        <Readout
          label="People on frame"
          tone={state.peopleOnFrame > 0 ? "normal" : "quiet"}
        >
          {showSkeleton
            ? state.peopleOnFrame > PLAYERS_DRAWN
              ? `${PLAYERS_DRAWN} drawn of ${state.peopleOnFrame} found`
              : state.peopleOnFrame > 0
                ? state.peopleOnFrame
                : poseTrack && poseTrack.n_frames_with_a_pose > 0
                  ? "0"
                  : "no pose run here"
            : "skeletons off"}
        </Readout>
        <Readout label="Posed in window" tone="quiet">
          {poseTrack
            ? `${poseTrack.n_frames_with_a_pose.toLocaleString()} of ${poseTrack.n_frames_requested.toLocaleString()} frames`
            : "-"}
        </Readout>
          </div>
          </div>
        </div>
      )}

      {/* Discoverable rather than secret. An analysis tool whose shortcuts are
          only in the source is a tool nobody scrubs frame by frame with. */}
      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 px-1 text-[10px] text-ink-faint">
        {[
          ["space", "play"],
          ["J / L", "half second"],
          [", .", "frame"],
          ["shift , .", "10 frames"],
          ["arrows", "second"],
          ["[ ]", "rally"],
          ["O", "overlay"],
          ["K", "skeleton"],
        ].map(([keys, what]) => (
          <span key={keys} className="inline-flex items-center gap-1.5">
            <kbd className="rounded border border-line bg-fill px-1.5 py-0.5 font-mono text-[10px] text-ink-muted">
              {keys}
            </kbd>
            {what}
          </span>
        ))}
      </div>

      {/* The full disclosure, folded: the headline sentence is always
          visible as the summary, and the paragraph that was a wall of text
          under the console opens on demand. Nothing was cut. */}
      <details className="mt-2 px-1">
        <summary className="cursor-pointer list-none text-[11px] text-ink-muted marker:content-none">
          <strong className="font-medium">
            A marker is not evidence the ball is there.
          </strong>{" "}
          <span className="text-ink-faint underline decoration-dotted underline-offset-2">
            How to read this overlay
          </span>
        </summary>
        <p className="mt-2 text-[11px] leading-relaxed text-ink-faint">
          The marker is the detector&apos;s own output on the frame being
          shown, at the position it recorded, and where a frame has none the
          overlay draws nothing rather than interpolating a plausible one.
          Measured 2026-08-14: the detector emits a position on every frame it
          processes, with no null coordinates anywhere in the 80,936 rows and{" "}
          <code className="font-mono">visible</code> true on all of them, so it
          never declines to answer. That is why the overlay is drawn{" "}
          <strong className="font-medium text-ink-muted">
            only inside a rally the segmenter produced
          </strong>
          : between points it would otherwise track whatever the model found
          most ball-like on a crowd shot. Those spans come from a segmenter
          measured at 0.465 boundary recall and 0.195 precision, so what you
          are seeing is bounded by a model rather than by a human. Whether an
          emitted position is <em>correct</em> is{" "}
          <code className="font-mono">ball_detection_rate</code>, gated at 0 of
          500 labels. The counts in the console are coverage and are not
          divided, because their ratio would read as that gated number. The
          skeletons are the pose model&apos;s own output, drawn joint for joint
          with no smoothing and no score threshold; the model reports umpire
          and crowd as readily as players, so the layer draws only the two
          largest figures and the People readout states how many more it
          found. They appear only where a pose job has run, they are not gated
          to rally spans because a detected person is checkable by eye in a
          way a ball marker is not, and nothing derived from them is a
          measurement while{" "}
          <code className="font-mono">stroke_side_accuracy</code> sits at 0 of
          its 200 labels.
        </p>
      </details>
    </div>
  );
}

export type { BallTrack };
