"use client";

/**
 * The ball, drawn on the footage.
 *
 * Spec section 9 asked `/dashboard/matches/[id]` for a "video player with
 * trajectory overlay, rally timeline, bounce markers". Phase 5 built the
 * timeline and a 3D scene beside the video, and neither of the two things that
 * go on it. This is one of them; the bounce markers below are the other.
 *
 * **Driven by the video's own clock, never by its own.** `requestVideoFrameCallback`
 * hands back the media time of the frame the compositor is actually showing, so
 * the marker is on the frame the viewer is looking at rather than on the frame a
 * `requestAnimationFrame` loop guessed at. Where it is unavailable the fallback
 * still reads `video.currentTime` rather than integrating a clock of its own.
 * ProVision's equivalent looks alive and loops on `clock.elapsedTime`, which is
 * an animation rather than a measurement; this is the difference between the two
 * and it is the whole reason the overlay is worth building.
 *
 * **Nothing is drawn on a frame with no detection.** Not a held position, not an
 * interpolated one. See `lib/overlay.ts`, which holds that rule and its tests.
 * The readout says "no detection" instead, because a viewer who sees an empty
 * frame should be told which of the two reasons it is.
 */

import { useCallback, useEffect, useRef } from "react";

import type { BallPoint, BallTrack } from "@/lib/api";
import { timeToFrame } from "@/lib/frames";
import {
  BOUNCE_HOLD_FRAMES,
  activeBounces,
  fitContain,
  indexByFrame,
  insideSpan,
  pointAtFrame,
  project,
  stepIntoFrame,
  trailSegments,
  type Span,
} from "@/lib/overlay";

/** Read once per draw. A CSS variable is the single source for these colours. */
function tokens(element: HTMLElement) {
  const style = getComputedStyle(element);
  return {
    ball: style.getPropertyValue("--overlay-ball").trim() || "#22d3ee",
    trail: style.getPropertyValue("--overlay-trail").trim() || "#22d3ee",
    bounce: style.getPropertyValue("--overlay-bounce").trim() || "#fbbf24",
    halo: style.getPropertyValue("--overlay-halo").trim() || "rgba(0,0,0,.55)",
  };
}

export interface OverlayFrameState {
  frame: number;
  /** Null when this frame carries no detection. The readout renders that. */
  hasPoint: boolean;
  /** Bounces currently on screen, including ones with no pixel to draw at. */
  bouncesInView: number;
  /**
   * Whether the playhead is inside a produced rally.
   *
   * False between points, and nothing is drawn there. See `insideSpan` in
   * `lib/overlay.ts` for why that is a correctness fix rather than a tidy up.
   */
  insideRally: boolean;
  /**
   * How far the detected position moved since the previous frame, in source
   * pixels, or null when either frame has no detection.
   *
   * Reported rather than judged. The detector is 87.9 percent within one ball
   * diameter, so about one frame in eight the marker is not on the ball, and
   * this is the only per frame signal a viewer has for which frame they are
   * looking at. There is no threshold here and no colour change: naming a
   * distance above which a detection is wrong is a metric definition and
   * belongs to the project owner.
   */
  stepPx: number | null;
}

export function BallOverlay({
  videoRef,
  track,
  spans,
  fps,
  enabled = true,
  onFrame,
}: {
  videoRef: React.RefObject<HTMLVideoElement | null>;
  /** The window covering the current playhead, or null while it loads. */
  track: BallTrack | null;
  /**
   * The rally spans produced for this video. The overlay draws only inside one.
   *
   * Passing an empty array suppresses the overlay entirely, which is the right
   * behaviour for a video the segmenter produced nothing for: there is no
   * evidence about where a rally is, so there is nothing to draw over.
   */
  spans: Span[];
  fps: number;
  enabled?: boolean;
  /**
   * Called as playback moves, throttled. Deliberately not called per frame:
   * at 50 fps a React state update per frame is fifty renders a second of a
   * page holding a 3D scene, and the readout does not need that resolution.
   */
  onFrame?: (state: OverlayFrameState) => void;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const lastReport = useRef(0);

  // The index is rebuilt only when the window changes, not on every frame.
  const byFrame = useRef<Map<number, BallPoint>>(new Map());
  useEffect(() => {
    byFrame.current = indexByFrame(track?.points ?? []);
  }, [track]);

  const draw = useCallback(
    (mediaTime: number) => {
      const canvas = canvasRef.current;
      const video = videoRef.current;
      if (!canvas || !video) return;

      const context = canvas.getContext("2d");
      if (!context) return;

      // Match the backing store to the CSS box, so the marker is crisp on a
      // high density display rather than a blurred blob.
      const ratio = window.devicePixelRatio || 1;
      const box = canvas.getBoundingClientRect();
      const width = Math.round(box.width * ratio);
      const height = Math.round(box.height * ratio);
      if (canvas.width !== width || canvas.height !== height) {
        canvas.width = width;
        canvas.height = height;
      }
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      context.clearRect(0, 0, box.width, box.height);

      if (!enabled || !track) return;

      const sourceWidth = video.videoWidth || track.width || 1920;
      const sourceHeight = video.videoHeight || track.height || 1080;
      const fit = fitContain(sourceWidth, sourceHeight, box.width, box.height);
      const frame = timeToFrame(mediaTime, fps);
      const colour = tokens(canvas);

      const index = byFrame.current;
      const rally = insideSpan(spans, frame);

      // Between points the detector still reports a position, because it never
      // declines to answer. Drawing it puts a ball on a crowd shot.
      if (!rally) {
        const now = performance.now();
        if (onFrame && now - lastReport.current > 80) {
          lastReport.current = now;
          onFrame({
            frame,
            hasPoint: false,
            bouncesInView: 0,
            insideRally: false,
            stepPx: null,
          });
        }
        return;
      }

      const segments = trailSegments(index, frame);
      const current = pointAtFrame(index, frame);

      // ---- the trail, one stroke per run of frame-adjacent detections -------
      context.lineCap = "round";
      context.lineJoin = "round";
      for (const segment of segments) {
        if (segment.length < 2) continue;
        for (let i = 1; i < segment.length; i += 1) {
          const from = project(segment[i - 1], fit);
          const to = project(segment[i], fit);
          // Fade and thin toward the oldest end, so direction reads without
          // an arrowhead.
          const age = frame - segment[i].frame_idx;
          const strength = Math.max(0, 1 - age / 12);
          context.globalAlpha = 0.15 + strength * 0.55;
          context.strokeStyle = colour.trail;
          context.lineWidth = 1.5 + strength * 2.5;
          context.beginPath();
          context.moveTo(from.x, from.y);
          context.lineTo(to.x, to.y);
          context.stroke();
        }
      }
      context.globalAlpha = 1;

      // ---- bounce markers ---------------------------------------------------
      for (const { bounce, distance } of activeBounces(track.bounces, frame)) {
        if (bounce.x_px === null || bounce.y_px === null) continue;
        const at = project({ x_px: bounce.x_px, y_px: bounce.y_px }, fit);
        const nearness = 1 - Math.abs(distance) / BOUNCE_HOLD_FRAMES;
        // A ring that expands as the contact passes, so the eye is drawn to
        // the moment rather than to a static dot.
        const radius = 6 + (1 - nearness) * 22;
        context.globalAlpha = Math.max(0, nearness) * 0.9;
        context.strokeStyle = colour.bounce;
        context.lineWidth = 2;
        context.beginPath();
        context.arc(at.x, at.y, radius, 0, Math.PI * 2);
        context.stroke();

        context.globalAlpha = Math.max(0, nearness);
        context.fillStyle = colour.bounce;
        context.beginPath();
        context.arc(at.x, at.y, 3, 0, Math.PI * 2);
        context.fill();
      }
      context.globalAlpha = 1;

      // ---- the ball, only where one was detected ---------------------------
      if (current) {
        const at = project(current, fit);
        // A dark halo first, because the accent alone disappears against a
        // pale ball or a lit table.
        context.fillStyle = colour.halo;
        context.beginPath();
        context.arc(at.x, at.y, 11, 0, Math.PI * 2);
        context.fill();

        context.strokeStyle = colour.ball;
        context.lineWidth = 2;
        context.globalAlpha = 0.9;
        context.beginPath();
        context.arc(at.x, at.y, 9, 0, Math.PI * 2);
        context.stroke();

        context.globalAlpha = 1;
        context.fillStyle = colour.ball;
        context.beginPath();
        context.arc(at.x, at.y, 3.5, 0, Math.PI * 2);
        context.fill();
      }

      // ---- report, throttled ------------------------------------------------
      const now = performance.now();
      if (onFrame && now - lastReport.current > 80) {
        lastReport.current = now;
        onFrame({
          frame,
          hasPoint: current !== null,
          bouncesInView: activeBounces(track.bounces, frame).length,
          insideRally: true,
          stepPx: stepIntoFrame(index, frame),
        });
      }
    },
    [videoRef, track, spans, fps, enabled, onFrame],
  );

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    let cancelled = false;
    let rafHandle = 0;
    let vfcHandle = 0;

    // `requestVideoFrameCallback` reports the media time of the frame being
    // presented. That is the correct clock and rAF is the fallback, not the
    // other way round.
    type WithVfc = HTMLVideoElement & {
      requestVideoFrameCallback?: (
        cb: (now: number, meta: { mediaTime: number }) => void,
      ) => number;
      cancelVideoFrameCallback?: (handle: number) => void;
    };
    const element = video as WithVfc;

    if (typeof element.requestVideoFrameCallback === "function") {
      const step = (_now: number, meta: { mediaTime: number }) => {
        if (cancelled) return;
        draw(meta.mediaTime);
        vfcHandle = element.requestVideoFrameCallback!(step);
      };
      vfcHandle = element.requestVideoFrameCallback(step);
    } else {
      const step = () => {
        if (cancelled) return;
        draw(video.currentTime);
        rafHandle = requestAnimationFrame(step);
      };
      rafHandle = requestAnimationFrame(step);
    }

    // A paused video presents no new frames, so neither loop fires. Redraw on
    // seek and on resize, or the marker sits at the frame playback stopped on
    // while the picture underneath has moved.
    const redraw = () => draw(video.currentTime);
    video.addEventListener("seeked", redraw);
    video.addEventListener("loadedmetadata", redraw);
    const observer = new ResizeObserver(redraw);
    observer.observe(video);

    return () => {
      cancelled = true;
      if (rafHandle) cancelAnimationFrame(rafHandle);
      if (vfcHandle && element.cancelVideoFrameCallback) {
        element.cancelVideoFrameCallback(vfcHandle);
      }
      video.removeEventListener("seeked", redraw);
      video.removeEventListener("loadedmetadata", redraw);
      observer.disconnect();
    };
  }, [draw, videoRef]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden
      className="pointer-events-none absolute inset-0 size-full"
    />
  );
}
