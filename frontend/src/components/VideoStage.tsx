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

import { useCallback, useRef, useState } from "react";
import { Circle, CircleDot, Crosshair, Layers } from "lucide-react";

import { BallOverlay, type OverlayFrameState } from "@/components/BallOverlay";
import { Badge, Button } from "@/components/ui";
import type { BallTrack, Rally } from "@/lib/api";
import { formatTimecode } from "@/lib/frames";
import { useBallTrack } from "@/lib/useBallTrack";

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
  videoRef,
}: {
  mediaUrl: string | null;
  videoId: string | null;
  fps: number;
  selected: Rally | null;
  videoRef: React.RefObject<HTMLVideoElement | null>;
}) {
  const [state, setState] = useState<OverlayFrameState>({
    frame: 0,
    hasPoint: false,
    bouncesInView: 0,
  });
  const [showOverlay, setShowOverlay] = useState(true);
  const { track, loading } = useBallTrack(videoId, state.frame);

  // The callback identity has to be stable or the draw loop tears down and
  // rebuilds on every report, which is a subscription churn at 12 Hz.
  const onFrame = useCallback((next: OverlayFrameState) => {
    setState((previous) =>
      previous.frame === next.frame
        && previous.hasPoint === next.hasPoint
        && previous.bouncesInView === next.bouncesInView
        ? previous
        : next,
    );
  }, []);

  const containerRef = useRef<HTMLDivElement | null>(null);

  return (
    <div className="overflow-hidden rounded-panel border border-line bg-black shadow-e3">
      <div ref={containerRef} className="relative aspect-video w-full">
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
              fps={fps}
              enabled={showOverlay}
              onFrame={onFrame}
            />

            {/* Chrome on a scrim over the picture, so nothing steals space from
                the frame itself. Pointer events are off on the scrim and back
                on for the control, or the video's own controls stop working. */}
            <div className="pointer-events-none absolute inset-x-0 top-0 flex items-start justify-between gap-3 bg-gradient-to-b from-black/70 to-transparent p-3">
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge tone="mono" size="sm">
                  frame {state.frame.toLocaleString()}
                </Badge>
                <Badge tone="mono" size="sm">
                  {formatTimecode(state.frame / fps)}
                </Badge>
                {showOverlay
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

              <Button
                type="button"
                size="sm"
                variant={showOverlay ? "active" : "secondary"}
                aria-pressed={showOverlay}
                onClick={() => setShowOverlay(!showOverlay)}
                className="pointer-events-auto"
              >
                <Crosshair className="size-3" aria-hidden />
                Overlay
              </Button>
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

      {/* The strip. Counts, never a rate. */}
      <div className="grid grid-cols-2 gap-4 border-t border-line bg-surface-1 px-4 py-3 sm:grid-cols-4">
        <Readout label="Rally">
          {selected ? `${selected.source_ref} · ${selected.start_frame}` : "none"}
        </Readout>
        <Readout label="Bounces in view">{state.bouncesInView}</Readout>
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
      </div>

      <p className="border-t border-line bg-surface-1 px-4 pb-3 text-[11px] leading-relaxed text-ink-faint">
        The marker is the detector&apos;s own output on the frame being shown, at
        the position it recorded, and where a frame has none the overlay draws
        nothing rather than interpolating a plausible one.{" "}
        <strong className="font-medium text-ink-muted">
          A marker is not evidence the ball is there.
        </strong>{" "}
        Measured 2026-08-14: the detector emits a position on every frame it
        processes, with no null coordinates anywhere in the 80,936 rows and{" "}
        <code className="font-mono">visible</code> true on all of them, so it
        never declines to answer. A gap therefore means no detect job covered
        that footage, not that the ball was lost. Whether an emitted position is{" "}
        <em>correct</em> is{" "}
        <code className="font-mono">ball_detection_rate</code>, gated at 0 of 500
        labels. The two counts above are coverage and are not divided, because
        their ratio would read as that gated number.
      </p>
    </div>
  );
}

export type { BallTrack };
