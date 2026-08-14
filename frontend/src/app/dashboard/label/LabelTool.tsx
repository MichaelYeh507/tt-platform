"use client";

/**
 * The labeling tool. Spec section 8.
 *
 * Keyboard driven, because the throughput target is what makes Phase 3
 * survivable and a mouse in the hot path is what makes labeling feel like a
 * chore.
 *
 * **Navigation is a shuttle, not a stepper.** Spec section 8 says "J/L scrub",
 * and scrub in every editor that has ever had a J and an L key means variable
 * speed transport: tap again to go faster, tap the other way to reverse. The
 * first build read it as a fixed frame step, which made crossing a 30,000 frame
 * source 600 keypresses and left the mouse slider as the only coarse control.
 *
 * Three things had to change together for it to feel right.
 *
 * Seeks are **coalesced**. One is in flight at a time and the target is always
 * the most recent request, so holding a key or dragging the timeline collapses
 * to the frame you ended on instead of replaying every frame you passed
 * through. The first build awaited each seek in the key handler, so auto repeat
 * queued them and the lag grew with how long you held the key.
 *
 * Reverse is **simulated**. HTML5 video has no negative playback rate, so
 * reverse shuttle runs a clock and seeks backwards by elapsed time times rate.
 * A backward seek on a real 1080p labeling copy measures about 59 ms at p50,
 * not the 8.3 ms the keyframe interval sweep reported: that sweep ran at
 * 960x540 on a flat synthetic field, and four times the pixels of real footage
 * is most of the difference. 59 ms is why the coalescing below is not optional.
 * A reverse tick asks for one frame and gets whatever the clock says has
 * elapsed by the time it lands, which is the right behaviour: the speed stays
 * honest and only the smoothness suffers.
 *
 * Frame stepping moved to **, and .**, which is where every editor puts it and
 * which frees J and L to mean speed.
 *
 * Three rules from CLAUDE.md are visible in what this component does and does
 * not do.
 *
 * Hard rule 6: no model output is rendered. There is no overlay, no detection,
 * no predicted rally span. The API has nowhere to put one, and this component
 * asks for nothing that could carry one. What it does render is the labeler's
 * own marks, which is not the same thing: seeing your own previous decision is
 * what append-only labeling is for.
 *
 * Hard rule 10: a boundary is one event. The tool marks a start or an end, one
 * at a time, and the counter says "boundaries" rather than "rallies".
 *
 * Hard rule 1: progress is a count against a seeded threshold, shown as
 * "47 of 100", never as a percentage of a claim.
 *
 * The throughput target of 150 an hour is deliberately not displayed as a goal
 * to hit. It is a number to measure, and a labeler racing a visible target is a
 * labeler whose speed is no longer a measurement of anything.
 */

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import {
  ApiError,
  api,
  type BoundaryKind,
  type Label,
  type LabelSet,
  type LabelSetProgress,
  type Video,
} from "@/lib/api";
import { clampFrame, formatTimecode, seekToFrame, timeToFrame } from "@/lib/frames";

/**
 * Shuttle speeds, in multiples of real time. Each tap moves one along.
 *
 * It stops at 8 because that is where the browser stops. Measured in Chromium
 * on a 1080p50 labeling copy, effective rate against requested:
 *
 *   1x -> 1.0x    2x -> 2.0x    4x -> 4.0x    8x -> 7.3x    16x -> 8.1x
 *
 * So 16x decodes no faster than 8x and only misreports what the tool is doing.
 * Coarse movement past this speed is the arrow keys, which seek rather than
 * decode and so are not bounded by it.
 */
const SHUTTLE_RATES = [1, 2, 4, 8] as const;

/** Frame step sizes for `,` and `.`, plain and with modifiers. */
const STEP_PLAIN = 1;
const STEP_SHIFT = 10;

/**
 * Coarse jumps for the arrow keys, in seconds. These are seeks, so they cost
 * one seek regardless of distance rather than scaling with it, which is what
 * makes them the right tool for crossing a source rather than a faster shuttle.
 */
const JUMP_SECONDS = 5;
const JUMP_SECONDS_SHIFT = 30;

interface Props {
  labelSet: LabelSet;
  videos: Video[];
}

interface Toast {
  text: string;
  tone: "ok" | "warn" | "error";
  at: number;
}

export default function LabelTool({ labelSet, videos }: Props) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [video, setVideo] = useState<Video | null>(videos[0] ?? null);
  const [media, setMedia] = useState<{ videoId: string; url: string } | null>(
    null,
  );
  const [frame, setFrame] = useState(videos[0]?.first_labelable_frame ?? 0);
  const [kind, setKind] = useState<BoundaryKind>("start");
  const [ambiguous, setAmbiguous] = useState(false);
  /**
   * Whether the next mark bounds a slow motion replay rather than a rally.
   *
   * A replay is the same point again from a different camera, so it is not a
   * rally: there is one calibration per video fitted to the main camera, and a
   * replay's bounce coordinates would be projected through the wrong homography
   * entirely. It is marked anyway so Phase 4 can attribute the segmenter's
   * false positives, because the segmenter has no shot change signal and fires
   * inside replays, and replay footage measures about equal in volume to rally
   * footage. Replay marks never reach the gate; the API counts them separately.
   */
  const [replay, setReplay] = useState(false);
  /**
   * Whether the next mark bounds a service let rather than a scored point.
   *
   * Unlike a replay, a let IS a rally: the ball was in play, it is the main
   * camera, the calibration is right, and the segmenter firing there is correct
   * behaviour rather than a false positive. ITTF puts the ball in play until the
   * rally "is decided as a let or a point", so a let is a completed rally that
   * scored nothing, and the replayed point is a second rally.
   *
   * So a let counts toward the gate. The flag exists only so Phase 5 can keep a
   * one second non-point out of a rally length distribution without losing the
   * fact that it happened.
   */
  const [isLet, setIsLet] = useState(false);
  /** Signed: magnitude is the rate, sign is direction, 0 is stopped. */
  const [shuttle, setShuttle] = useState(0);
  const [labels, setLabels] = useState<Label[]>([]);
  const [progress, setProgress] = useState<LabelSetProgress | null>(null);
  const [toast, setToast] = useState<Toast | null>(null);
  const [busy, setBusy] = useState(false);

  const mediaUrl = video && media?.videoId === video.id ? media.url : null;
  const fps = video?.fps ?? 50;
  const firstFrame = video?.first_labelable_frame ?? 0;
  const lastFrame = Math.max(firstFrame, (video?.frame_count ?? 1) - 1);
  const frozen = labelSet.frozen_at !== null;

  // The current frame, readable from inside animation callbacks without making
  // them depend on a re-render. Written by every place that moves the playhead
  // and mirrored here for anything that sets `frame` some other way. Not
  // assigned during render, which React 19 forbids and which would also make
  // the value depend on when a render happened to run.
  const frameRef = useRef(frame);
  useEffect(() => {
    frameRef.current = frame;
  }, [frame]);

  const say = useCallback((text: string, tone: Toast["tone"] = "ok") => {
    setToast({ text, tone, at: Date.now() });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(timer);
  }, [toast]);

  // ---------------------------------------------------------------- seeking

  // One seek in flight, target always the latest request. Without this, holding
  // a key queues a seek per repeat and the video walks through every frame you
  // asked for in turn, arriving later and later behind the keyboard.
  const targetRef = useRef<number | null>(null);
  const seekingRef = useRef(false);

  // Where to put the playhead once media loads. The media element reloads on a
  // source change and again whenever a ticket is replaced, and landing on
  // `firstLabelableFrame` every time would throw away the labeler's position
  // for a reason that has nothing to do with them.
  const resumeFrameRef = useRef<number | null>(null);

  // Set while a fresh media ticket is being fetched, so a burst of failed seeks
  // asks for one ticket rather than one each.
  const recoveringRef = useRef(false);

  /**
   * Re-point the element at the same footage with a new ticket, and go back.
   *
   * A ticket lives in the `src`, so this reloads the media, which is why
   * `resumeFrameRef` exists. The expiry slides on use, so an active session no
   * longer reaches this path at all; a labeler who stops to think for longer
   * than the lifetime still does.
   */
  const recoverMedia = useCallback(async () => {
    if (!video || recoveringRef.current) return;
    recoveringRef.current = true;
    resumeFrameRef.current = frameRef.current;
    try {
      const url = await api.mediaUrl(video.id);
      setMedia({ videoId: video.id, url });
      say("media reconnected, back where you left it", "warn");
    } catch (error) {
      say(
        error instanceof ApiError
          ? `could not reconnect the media: ${error.message}`
          : "could not reconnect the media",
        "error",
      );
    } finally {
      recoveringRef.current = false;
    }
  }, [video, say]);

  // A loop rather than a recursive callback, so it does not need to name
  // itself, and so that everything requested while a seek is in flight
  // collapses to the last one instead of being replayed in order.
  //
  // **`seekingRef` is a latch held across an await, so whatever it waits on has
  // to be guaranteed to settle.** It was not until 2026-08-13: `seekToFrame`
  // resolved only on a `seeked` event, and a seek into footage the element
  // cannot fetch never fires one. A single such seek left this latch true for
  // the life of the page, after which every later seek was dropped on the first
  // line while `goto` went on moving the frame counter. The counter jumped to
  // the mark and the picture stayed put, `[` and `]` appeared to do nothing,
  // and play stopped responding because the element was still seeking. Only a
  // reload recovered it.
  const pump = useCallback(async () => {
    const element = videoRef.current;
    if (!element || seekingRef.current) return;
    seekingRef.current = true;
    try {
      while (targetRef.current !== null) {
        const next = targetRef.current;
        targetRef.current = null;
        const outcome = await seekToFrame(element, next, fps);
        if (outcome === "failed") {
          // Drop the queue rather than retrying into the same wall, and get a
          // fresh ticket. Returning here still runs the `finally`, so the latch
          // is released whichever way this exits.
          targetRef.current = null;
          setShuttle(0);
          void recoverMedia();
          return;
        }
      }
    } finally {
      seekingRef.current = false;
    }
  }, [fps, recoverMedia]);

  const goto = useCallback(
    (target: number) => {
      if (!video) return;
      const next = clampFrame(Math.round(target), firstFrame, lastFrame);
      frameRef.current = next;
      setFrame(next);
      targetRef.current = next;
      void pump();
    },
    [video, firstFrame, lastFrame, pump],
  );

  // ------------------------------------------------------------- transport

  const stop = useCallback(() => setShuttle(0), []);

  const shuttleBy = useCallback((direction: -1 | 1) => {
    setShuttle((current) => {
      // Changing direction starts over at 1x rather than mirroring the speed,
      // because the usual reason to reverse is that you overshot.
      if (current === 0 || Math.sign(current) !== direction) return direction;
      const index = SHUTTLE_RATES.indexOf(
        Math.abs(current) as (typeof SHUTTLE_RATES)[number],
      );
      const next = SHUTTLE_RATES[Math.min(index + 1, SHUTTLE_RATES.length - 1)];
      return direction * next;
    });
  }, []);

  const step = useCallback(
    (direction: -1 | 1, size: number) => {
      setShuttle(0);
      goto(frameRef.current + direction * size);
    },
    [goto],
  );

  // Forward transport is the element's own playback, which is smooth and does
  // not cost a seek per frame.
  //
  // **A rejected `play()` is not always a refusal.** A seek in flight cancels a
  // pending play request with an `AbortError`, which is what pressing space
  // straight after `[`, `]` or a click on a mark does, and treating that as a
  // failure dropped the shuttle back to zero: space looked dead exactly when it
  // had just been used to jump somewhere. So an abort waits for the seek to
  // land and asks again, and only a real refusal stops the transport.
  useEffect(() => {
    const element = videoRef.current;
    if (!element) return;
    if (shuttle <= 0) {
      element.pause();
      return;
    }

    let cancelled = false;
    element.playbackRate = shuttle;

    const giveUp = () => {
      if (!cancelled) setShuttle(0);
    };
    const retryWhenSettled = () => {
      element.removeEventListener("seeked", retryWhenSettled);
      if (cancelled) return;
      void element.play().catch(giveUp);
    };

    void element.play().catch((error: unknown) => {
      if (cancelled) return;
      if (error instanceof DOMException && error.name === "AbortError") {
        element.addEventListener("seeked", retryWhenSettled);
        return;
      }
      giveUp();
    });

    return () => {
      cancelled = true;
      element.removeEventListener("seeked", retryWhenSettled);
    };
  }, [shuttle]);

  // Reverse transport is simulated, because HTML5 video has no negative rate.
  // A clock rather than a fixed step per tick, so the speed is honest whatever
  // the frame rate of the animation callback turns out to be.
  useEffect(() => {
    if (shuttle >= 0) return;
    let raf = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const elapsed = (now - last) / 1000;
      last = now;
      const back = Math.max(1, Math.round(elapsed * fps * -shuttle));
      const next = clampFrame(frameRef.current - back, firstFrame, lastFrame);
      frameRef.current = next;
      setFrame(next);
      targetRef.current = next;
      void pump();
      if (next <= firstFrame) {
        setShuttle(0);
        return;
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [shuttle, fps, firstFrame, lastFrame, pump]);

  // While playing forward the clock moves, not the frame counter, so read it
  // back. Also stops at the end of the labelable range rather than running on.
  useEffect(() => {
    if (shuttle <= 0) return;
    let raf = 0;
    const tick = () => {
      const element = videoRef.current;
      if (element) {
        const current = timeToFrame(element.currentTime, fps);
        frameRef.current = current;
        setFrame(current);
        if (current >= lastFrame) {
          setShuttle(0);
          return;
        }
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [shuttle, fps, lastFrame]);

  // ---------------------------------------------------------------- labels

  useEffect(() => {
    if (!video) return;
    let cancelled = false;
    api
      .mediaUrl(video.id)
      .then((url) => {
        if (!cancelled) setMedia({ videoId: video.id, url });
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          say(
            error instanceof ApiError ? error.message : "could not load media",
            "error",
          );
        }
      });
    return () => {
      cancelled = true;
    };
  }, [video, say]);

  const refresh = useCallback(async () => {
    if (!video) return;
    try {
      const [marks, counts] = await Promise.all([
        api.listLabels(labelSet.id, video.id),
        api.progress(labelSet.id),
      ]);
      setLabels(marks);
      setProgress(counts);
    } catch (error) {
      say(error instanceof ApiError ? error.message : "could not load labels", "error");
    }
  }, [labelSet.id, video, say]);

  useEffect(() => {
    const timer = setTimeout(() => void refresh(), 0);
    return () => clearTimeout(timer);
  }, [refresh]);

  const mark = useCallback(async () => {
    if (!video || busy) return;
    if (frozen) {
      say("this set is frozen; labels cannot be added", "warn");
      return;
    }
    // Marking is a decision about one frame, so stop moving first.
    setShuttle(0);
    const at = frameRef.current;
    setBusy(true);
    try {
      await api.appendLabel(labelSet.id, {
        video_id: video.id,
        frame_idx: at,
        payload: {
          kind,
          ...(replay ? { replay: true } : {}),
          ...(isLet ? { let: true } : {}),
        },
        ambiguous,
        note: null,
      });
      say(
        `${replay ? "replay " : ""}${isLet ? "let " : ""}${kind} at frame ${at}` +
          `${ambiguous ? ", flagged ambiguous" : ""}`,
        "ok",
      );
      // Marking a start almost always means an end is next, and vice versa.
      setKind(kind === "start" ? "end" : "start");
      setAmbiguous(false);
      await refresh();
    } catch (error) {
      say(
        error instanceof ApiError ? error.message : "could not save the label",
        "error",
      );
    } finally {
      setBusy(false);
    }
  }, [video, busy, frozen, labelSet.id, kind, ambiguous, replay, isLet, say, refresh]);

  /**
   * The mark made most recently, which is what undo has to remove.
   *
   * Not `labels[labels.length - 1]`, which is what this was until 2026-08-13.
   * `GET /label-sets/{id}/labels` orders by `frame_idx`, so the last element is
   * the mark furthest into the source rather than the newest one. The two agree
   * only while labeling strictly forward, and they stop agreeing the moment the
   * labeler jumps back to fix something, which is exactly when undo is reached
   * for. `labeled_at` is what the question is actually about.
   */
  const newestLabel = useMemo(
    () =>
      labels.reduce<Label | null>(
        (best, label) =>
          best === null || label.labeled_at > best.labeled_at ? label : best,
        null,
      ),
    [labels],
  );

  const removeLabel = useCallback(
    async (label?: Label) => {
      const doomed = label ?? newestLabel;
      if (!doomed) {
        say("nothing to undo", "warn");
        return;
      }
      if (frozen) {
        say("this set is frozen; labels cannot be removed", "warn");
        return;
      }
      try {
        await api.deleteLabel(labelSet.id, doomed.id);
        say(
          `removed ${doomed.payload.kind} at frame ${doomed.frame_idx}`,
          "ok",
        );
        // The next mark is almost always the one just removed, so put the
        // start/end toggle back where it was rather than leaving it flipped.
        if (doomed.payload.kind === "start" || doomed.payload.kind === "end") {
          setKind(doomed.payload.kind);
        }
        await refresh();
      } catch (error) {
        say(
          error instanceof ApiError
            ? error.message
            : // Not an ApiError means the request never got a response. Until
              // 2026-08-13 that was the normal case rather than the odd one:
              // the API's CORS config listed GET, POST and OPTIONS, so the
              // browser's preflight for DELETE was refused and `fetch` rejected
              // with a TypeError before anything left the page. No label could
              // be removed from the tool at all, by undo or by the cross, while
              // the route itself worked and its tests passed.
              "could not reach the API to remove the label",
          "error",
        );
      }
    },
    [newestLabel, frozen, labelSet.id, say, refresh],
  );

  const jumpToMark = useCallback(
    (direction: -1 | 1) => {
      const frames = labels
        .map((label) => label.frame_idx)
        .filter((f): f is number => f !== null)
        .sort((a, b) => a - b);
      const current = frameRef.current;
      const found =
        direction === 1
          ? frames.find((f) => f > current + 1)
          : [...frames].reverse().find((f) => f < current - 1);
      if (found === undefined) {
        say(direction === 1 ? "no later mark" : "no earlier mark", "warn");
        return;
      }
      setShuttle(0);
      goto(found);
    },
    [labels, goto, say],
  );

  // ------------------------------------------------------------- keyboard

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) {
        return;
      }
      if (event.metaKey || event.ctrlKey) return;

      const size = event.shiftKey ? STEP_SHIFT : STEP_PLAIN;
      const jumpSeconds = event.shiftKey ? JUMP_SECONDS_SHIFT : JUMP_SECONDS;
      switch (event.key.toLowerCase()) {
        case "j":
          event.preventDefault();
          shuttleBy(-1);
          break;
        case "l":
          event.preventDefault();
          shuttleBy(1);
          break;
        case " ":
          event.preventDefault();
          setShuttle((current) => (current === 0 ? 1 : 0));
          break;
        case ",":
          event.preventDefault();
          step(-1, size);
          break;
        case ".":
          event.preventDefault();
          step(1, size);
          break;
        case "arrowleft":
          event.preventDefault();
          step(-1, Math.round(jumpSeconds * fps));
          break;
        case "arrowright":
          event.preventDefault();
          step(1, Math.round(jumpSeconds * fps));
          break;
        case "[":
          event.preventDefault();
          jumpToMark(-1);
          break;
        case "]":
          event.preventDefault();
          jumpToMark(1);
          break;
        case "k":
          event.preventDefault();
          void mark();
          break;
        case "a":
          event.preventDefault();
          setAmbiguous((value) => !value);
          break;
        case "r":
          event.preventDefault();
          setReplay((value) => !value);
          break;
        case "n":
          event.preventDefault();
          setIsLet((value) => !value);
          break;
        case "u":
          event.preventDefault();
          void removeLabel();
          break;
        case "s":
          event.preventDefault();
          setKind("start");
          break;
        case "e":
          event.preventDefault();
          setKind("end");
          break;
        case "escape":
          event.preventDefault();
          stop();
          break;
        default:
          break;
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [shuttleBy, step, mark, jumpToMark, removeLabel, stop, fps]);

  const markFrames = useMemo(
    () =>
      labels
        .map((label) => ({
          frame: label.frame_idx ?? 0,
          kind: label.payload.kind,
          replay: label.payload.replay === true,
          id: label.id,
        }))
        .filter((m) => m.frame >= firstFrame),
    [labels, firstFrame],
  );

  const boundaryGate = progress?.gates[0];
  const span = Math.max(1, lastFrame - firstFrame);
  const speedLabel =
    shuttle === 0 ? "paused" : `${shuttle < 0 ? "reverse " : ""}${Math.abs(shuttle)}x`;

  return (
    <div className="min-h-screen bg-neutral-950 text-neutral-100">
      <header className="border-b border-neutral-800 px-6 py-3">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold">{labelSet.name}</h1>
            <p className="max-w-3xl text-xs text-neutral-500">
              {labelSet.protocol_note}
            </p>
          </div>
          <div className="text-right text-sm">
            {frozen ? (
              <span className="rounded bg-amber-900/60 px-2 py-1 text-amber-200">
                frozen {new Date(labelSet.frozen_at!).toLocaleString()}
              </span>
            ) : (
              <span className="text-neutral-400">open</span>
            )}
          </div>
        </div>
      </header>

      <div className="grid gap-6 p-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <section>
          <div className="relative overflow-hidden rounded-lg bg-black">
            {mediaUrl ? (
              <video
                ref={videoRef}
                src={mediaUrl}
                muted
                playsInline
                preload="auto"
                className="w-full"
                // Back to where the labeler was, not to the top of the source.
                // This fires on a source change, where `resumeFrameRef` is null
                // and the first labelable frame is right, and again whenever a
                // ticket is replaced, where it is not.
                onLoadedData={() => {
                  const resume = resumeFrameRef.current;
                  resumeFrameRef.current = null;
                  goto(resume ?? firstFrame);
                }}
                // A media error is the other way the element stops being able
                // to fetch bytes. Silence here is what made the failure look
                // like a frozen tool rather than a lost connection.
                onError={() => void recoverMedia()}
              />
            ) : (
              <div className="flex aspect-video items-center justify-center text-neutral-500">
                loading media
              </div>
            )}
            {shuttle !== 0 && (
              <div className="absolute right-3 top-3 rounded bg-black/70 px-2 py-1 font-mono text-sm text-sky-300">
                {speedLabel}
              </div>
            )}
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-4 font-mono text-sm">
            <span className="text-2xl font-semibold tabular-nums">
              {frame.toLocaleString()}
            </span>
            <span className="text-neutral-400">
              {formatTimecode(frame / fps)} · {fps} fps
            </span>
            <span className={shuttle === 0 ? "text-neutral-600" : "text-sky-400"}>
              {speedLabel}
            </span>
            <span className="text-neutral-600">
              labelable {firstFrame.toLocaleString()} to {lastFrame.toLocaleString()}
            </span>
          </div>

          {/* Timeline. The ticks are the labeler's own marks, not model output. */}
          <div className="relative mt-2">
            <input
              type="range"
              min={firstFrame}
              max={lastFrame}
              value={frame}
              onChange={(event) => {
                setShuttle(0);
                goto(Number(event.target.value));
              }}
              className="w-full accent-sky-500"
              aria-label="scrub"
            />
            <div className="pointer-events-none absolute inset-x-0 top-0 h-2">
              {markFrames.map((m) => (
                <span
                  key={m.id}
                  className={`absolute w-px ${
                    m.replay
                      ? "top-1 h-1 bg-violet-400"
                      : m.kind === "start"
                        ? "top-0 h-2 bg-emerald-400"
                        : "top-0 h-2 bg-rose-400"
                  }`}
                  style={{ left: `${((m.frame - firstFrame) / span) * 100}%` }}
                />
              ))}
            </div>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-2">
            <button
              onClick={() => setKind("start")}
              className={`rounded px-3 py-1.5 text-sm ${
                kind === "start"
                  ? "bg-emerald-600 text-white"
                  : "bg-neutral-800 text-neutral-300"
              }`}
            >
              start <kbd className="ml-1 opacity-60">S</kbd>
            </button>
            <button
              onClick={() => setKind("end")}
              className={`rounded px-3 py-1.5 text-sm ${
                kind === "end"
                  ? "bg-rose-600 text-white"
                  : "bg-neutral-800 text-neutral-300"
              }`}
            >
              end <kbd className="ml-1 opacity-60">E</kbd>
            </button>
            <button
              onClick={() => setAmbiguous((value) => !value)}
              className={`rounded px-3 py-1.5 text-sm ${
                ambiguous
                  ? "bg-amber-600 text-white"
                  : "bg-neutral-800 text-neutral-300"
              }`}
            >
              ambiguous <kbd className="ml-1 opacity-60">A</kbd>
            </button>
            <button
              onClick={() => setIsLet((value) => !value)}
              className={`rounded px-3 py-1.5 text-sm ${
                isLet ? "bg-cyan-700 text-white" : "bg-neutral-800 text-neutral-300"
              }`}
            >
              let <kbd className="ml-1 opacity-60">N</kbd>
            </button>
            <button
              onClick={() => setReplay((value) => !value)}
              className={`rounded px-3 py-1.5 text-sm ${
                replay ? "bg-violet-600 text-white" : "bg-neutral-800 text-neutral-300"
              }`}
            >
              replay <kbd className="ml-1 opacity-60">R</kbd>
            </button>
            <button
              onClick={() => void mark()}
              disabled={busy || frozen}
              className={`rounded px-4 py-1.5 text-sm font-semibold text-white disabled:opacity-40 ${
                replay ? "bg-violet-600" : "bg-sky-600"
              }`}
            >
              mark {replay ? "replay " : ""}
              {isLet ? "let " : ""}
              {kind} <kbd className="ml-1 opacity-60">K</kbd>
            </button>
            {/*
              Says which mark it will remove. Undo acting on "the newest" is
              only unambiguous while labeling forward, and the button used to
              take the last element of a list ordered by frame index, which is a
              different mark as soon as the labeler jumps back.
            */}
            <button
              onClick={(event) => {
                void removeLabel();
                event.currentTarget.blur();
              }}
              disabled={frozen || newestLabel === null}
              title={
                newestLabel
                  ? `remove the ${newestLabel.payload.kind} at frame ${newestLabel.frame_idx}, marked most recently`
                  : "nothing to undo"
              }
              className="rounded bg-neutral-800 px-3 py-1.5 text-sm text-neutral-300 disabled:opacity-40"
            >
              undo{" "}
              {newestLabel && (
                <span className="font-mono text-neutral-500">
                  {newestLabel.payload.kind} {newestLabel.frame_idx?.toLocaleString()}
                </span>
              )}{" "}
              <kbd className="ml-1 opacity-60">U</kbd>
            </button>
          </div>

          <dl className="mt-4 grid grid-cols-2 gap-x-8 gap-y-1 text-xs text-neutral-500 sm:grid-cols-3">
            <div>
              <kbd>J</kbd> / <kbd>L</kbd> shuttle to {SHUTTLE_RATES[SHUTTLE_RATES.length - 1]}x,
              tap again to go faster
            </div>
            <div>
              <kbd>space</kbd> play and pause · <kbd>esc</kbd> stop
            </div>
            <div>
              <kbd>,</kbd> / <kbd>.</kbd> one frame, <kbd>shift</kbd> ten
            </div>
            <div>
              <kbd>&larr;</kbd> / <kbd>&rarr;</kbd> {JUMP_SECONDS} s,{" "}
              <kbd>shift</kbd> {JUMP_SECONDS_SHIFT} s
            </div>
            <div>
              <kbd>[</kbd> / <kbd>]</kbd> previous and next mark
            </div>
            <div>
              <kbd>K</kbd> mark · <kbd>U</kbd> undo last
            </div>
            <div>
              <kbd>A</kbd> ambiguous · <kbd>R</kbd> replay · <kbd>N</kbd> let
            </div>
          </dl>

          {video?.development_reason && (
            <p className="mt-3 rounded border border-amber-900/60 bg-amber-950/40 p-3 text-xs text-amber-200">
              Frames before {firstFrame.toLocaleString()} are not labelable:{" "}
              {video.development_reason}.
            </p>
          )}
        </section>

        <aside className="space-y-6">
          <div>
            <label className="block text-xs uppercase tracking-wide text-neutral-500">
              source
            </label>
            <select
              value={video?.id ?? ""}
              onChange={(event) => {
                const next =
                  videos.find((v) => v.id === event.target.value) ?? null;
                setShuttle(0);
                setVideo(next);
                // A new source is not a resume, so the load below lands on the
                // first labelable frame rather than on a position belonging to
                // the source being left.
                resumeFrameRef.current = null;
                // Never land inside the development head of the new source.
                setFrame(next?.first_labelable_frame ?? 0);
              }}
              className="mt-1 w-full rounded bg-neutral-900 px-3 py-2 text-sm"
            >
              {videos.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.source_ref} · {(item.frame_count ?? 0).toLocaleString()} frames
                </option>
              ))}
            </select>
          </div>

          {boundaryGate && (
            <div>
              <div className="flex items-baseline justify-between text-sm">
                <span className="text-neutral-400">boundaries</span>
                <span className="font-mono">
                  {boundaryGate.have} of {boundaryGate.need}
                </span>
              </div>
              <div className="mt-1 h-2 w-full overflow-hidden rounded bg-neutral-800">
                <div
                  className="h-full bg-sky-500"
                  style={{
                    width: `${Math.min(100, (boundaryGate.have / boundaryGate.need) * 100)}%`,
                  }}
                />
              </div>
              <p className="mt-1 text-xs text-neutral-500">
                {boundaryGate.metric}: {boundaryGate.rationale}
              </p>
            </div>
          )}

          {progress && (
            <div className="space-y-1 text-sm">
              <div className="flex justify-between">
                <span className="text-neutral-400">total labels</span>
                <span className="font-mono">{progress.total_labels}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-neutral-400">ambiguous</span>
                <span className="font-mono">{progress.ambiguous_labels}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-violet-400">replay, not a rally</span>
                <span className="font-mono text-violet-400">
                  {progress.replay_labels}
                </span>
              </div>
              {Object.entries(progress.by_video).map(([ref, count]) => (
                <div key={ref} className="flex justify-between text-neutral-500">
                  <span>{ref}</span>
                  <span className="font-mono">{count}</span>
                </div>
              ))}
            </div>
          )}

          <div>
            <h2 className="text-xs uppercase tracking-wide text-neutral-500">
              marks on this source
            </h2>
            <ul className="mt-2 max-h-72 space-y-1 overflow-y-auto text-sm">
              {labels.length === 0 && <li className="text-neutral-600">none yet</li>}
              {labels.map((label) => (
                <li key={label.id} className="flex items-center gap-1">
                  <button
                    onClick={(event) => {
                      setShuttle(0);
                      goto(label.frame_idx ?? 0);
                      // Hand the keyboard back. A focused button swallows the
                      // next space as its own activation, which reads as the
                      // transport having stopped responding.
                      event.currentTarget.blur();
                    }}
                    className={`flex flex-1 justify-between rounded px-2 py-1 text-left hover:bg-neutral-800 ${
                      Math.abs((label.frame_idx ?? -1) - frame) <= 2
                        ? "bg-neutral-800"
                        : ""
                    }`}
                  >
                    <span
                      className={
                        label.payload.replay === true
                          ? "text-violet-400"
                          : label.payload.kind === "start"
                            ? "text-emerald-400"
                            : "text-rose-400"
                      }
                    >
                      {label.payload.replay === true && "replay "}
                      {label.payload.let === true && "let "}
                      {label.payload.kind}
                      {label.ambiguous && " ?"}
                    </span>
                    <span className="font-mono text-neutral-400">
                      {label.frame_idx?.toLocaleString()}
                    </span>
                  </button>
                  {/*
                    Removing one mark by name, rather than only being able to
                    undo the newest. This existed as a bare grey cross that was
                    effectively invisible against the panel, on a route the
                    browser was not allowed to call. Both are fixed; this is the
                    visible half.
                  */}
                  <button
                    onClick={(event) => {
                      void removeLabel(label);
                      event.currentTarget.blur();
                    }}
                    disabled={frozen}
                    title={`remove this ${label.payload.kind} at frame ${label.frame_idx}`}
                    className="rounded border border-neutral-700 px-2 py-1 text-xs text-neutral-300 hover:border-rose-500 hover:bg-rose-950 hover:text-rose-300 disabled:opacity-30"
                  >
                    remove
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </aside>
      </div>

      {toast && (
        <div
          className={`fixed bottom-6 left-1/2 -translate-x-1/2 rounded px-4 py-2 text-sm shadow-lg ${
            toast.tone === "error"
              ? "bg-rose-700 text-white"
              : toast.tone === "warn"
                ? "bg-amber-700 text-white"
                : "bg-neutral-800 text-neutral-100"
          }`}
        >
          {toast.text}
        </div>
      )}
    </div>
  );
}
