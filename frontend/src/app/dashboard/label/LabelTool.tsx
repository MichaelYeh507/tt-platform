"use client";

/**
 * The labeling tool. Spec section 8.
 *
 * Keyboard driven, because the throughput target is what makes Phase 3
 * survivable and a mouse in the hot path is what makes labeling feel like a
 * chore. J and L step, K marks, space plays, A flags ambiguity, S and E choose
 * which boundary is being marked.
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

/** How far J and L move, and the modifiers that change it. */
const STEP_PLAIN = 1;
const STEP_SHIFT = 10;
const STEP_ALT = 50;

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
  const [playing, setPlaying] = useState(false);
  const [labels, setLabels] = useState<Label[]>([]);
  const [progress, setProgress] = useState<LabelSetProgress | null>(null);
  const [toast, setToast] = useState<Toast | null>(null);
  const [busy, setBusy] = useState(false);

  const mediaUrl = video && media?.videoId === video.id ? media.url : null;
  const fps = video?.fps ?? 50;
  const firstFrame = video?.first_labelable_frame ?? 0;
  const lastFrame = Math.max(firstFrame, (video?.frame_count ?? 1) - 1);
  const frozen = labelSet.frozen_at !== null;

  const say = useCallback((text: string, tone: Toast["tone"] = "ok") => {
    setToast({ text, tone, at: Date.now() });
  }, []);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(timer);
  }, [toast]);

  // Load the media for the selected video.
  //
  // The loaded url is stored with the video it belongs to rather than being
  // cleared first. Clearing would be a synchronous state write inside an
  // effect, which costs a second render pass, and deriving instead means there
  // is no window in which a stale url is paired with a new video.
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
    // Wrapped rather than called directly: `refresh` writes state, and doing
    // that synchronously from an effect body triggers a cascading render.
    const timer = setTimeout(() => void refresh(), 0);
    return () => clearTimeout(timer);
  }, [refresh]);

  const goto = useCallback(
    async (target: number) => {
      const element = videoRef.current;
      if (!element || !video) return;
      const next = clampFrame(Math.round(target), firstFrame, lastFrame);
      setFrame(next);
      await seekToFrame(element, next, fps);
    },
    [video, firstFrame, lastFrame, fps],
  );

  const step = useCallback(
    (direction: -1 | 1, size: number) => {
      const element = videoRef.current;
      if (element && !element.paused) {
        element.pause();
        setPlaying(false);
      }
      void goto(frame + direction * size);
    },
    [frame, goto],
  );

  const mark = useCallback(async () => {
    if (!video || busy) return;
    if (frozen) {
      say("this set is frozen; labels cannot be added", "warn");
      return;
    }
    setBusy(true);
    try {
      await api.appendLabel(labelSet.id, {
        video_id: video.id,
        frame_idx: frame,
        payload: { kind },
        ambiguous,
        note: null,
      });
      say(
        `${kind} at frame ${frame}${ambiguous ? ", flagged ambiguous" : ""}`,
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
  }, [video, busy, frozen, labelSet.id, frame, kind, ambiguous, say, refresh]);

  const togglePlay = useCallback(() => {
    const element = videoRef.current;
    if (!element) return;
    if (element.paused) {
      void element.play();
      setPlaying(true);
    } else {
      element.pause();
      setPlaying(false);
      // Playing moves the clock rather than the frame counter, so resync.
      setFrame(timeToFrame(element.currentTime, fps));
    }
  }, [fps]);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement | null;
      if (target && ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) {
        return;
      }
      const size = event.altKey ? STEP_ALT : event.shiftKey ? STEP_SHIFT : STEP_PLAIN;
      switch (event.key.toLowerCase()) {
        case "j":
          event.preventDefault();
          step(-1, size);
          break;
        case "l":
          event.preventDefault();
          step(1, size);
          break;
        case "k":
          event.preventDefault();
          void mark();
          break;
        case " ":
          event.preventDefault();
          togglePlay();
          break;
        case "a":
          event.preventDefault();
          setAmbiguous((value) => !value);
          break;
        case "s":
          event.preventDefault();
          setKind("start");
          break;
        case "e":
          event.preventDefault();
          setKind("end");
          break;
        default:
          break;
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [step, mark, togglePlay]);

  // While playing, keep the frame readout honest without seeking.
  useEffect(() => {
    if (!playing) return;
    let raf = 0;
    const tick = () => {
      const element = videoRef.current;
      if (element) setFrame(timeToFrame(element.currentTime, fps));
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, fps]);

  const marksHere = useMemo(
    () => labels.filter((label) => Math.abs((label.frame_idx ?? -1) - frame) <= 2),
    [labels, frame],
  );

  const boundaryGate = progress?.gates[0];

  return (
    <div className="min-h-screen bg-neutral-950 text-neutral-100">
      <header className="border-b border-neutral-800 px-6 py-3">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <div>
            <h1 className="text-lg font-semibold">{labelSet.name}</h1>
            <p className="text-sm text-neutral-400">{labelSet.protocol_note}</p>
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
                onLoadedData={() => void goto(firstFrame)}
                onPause={() => setPlaying(false)}
              />
            ) : (
              <div className="flex aspect-video items-center justify-center text-neutral-500">
                loading media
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
            <span className="text-neutral-500">
              labelable {firstFrame.toLocaleString()} to {lastFrame.toLocaleString()}
            </span>
          </div>

          <input
            type="range"
            min={firstFrame}
            max={lastFrame}
            value={frame}
            onChange={(event) => void goto(Number(event.target.value))}
            className="mt-2 w-full accent-sky-500"
            aria-label="scrub"
          />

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
              onClick={() => void mark()}
              disabled={busy || frozen}
              className="rounded bg-sky-600 px-4 py-1.5 text-sm font-semibold text-white disabled:opacity-40"
            >
              mark {kind} <kbd className="ml-1 opacity-60">K</kbd>
            </button>
          </div>

          <p className="mt-3 text-xs text-neutral-500">
            <kbd>J</kbd> back · <kbd>L</kbd> forward · <kbd>shift</kbd> ten frames ·{" "}
            <kbd>alt</kbd> fifty · <kbd>space</kbd> play · <kbd>K</kbd> mark ·{" "}
            <kbd>A</kbd> ambiguous
          </p>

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
                setVideo(next);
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
              {labels.length === 0 && (
                <li className="text-neutral-600">none yet</li>
              )}
              {labels.map((label) => (
                <li key={label.id}>
                  <button
                    onClick={() => void goto(label.frame_idx ?? 0)}
                    className={`flex w-full justify-between rounded px-2 py-1 text-left hover:bg-neutral-800 ${
                      marksHere.some((m) => m.id === label.id)
                        ? "bg-neutral-800"
                        : ""
                    }`}
                  >
                    <span
                      className={
                        label.payload.kind === "start"
                          ? "text-emerald-400"
                          : "text-rose-400"
                      }
                    >
                      {label.payload.kind}
                      {label.ambiguous && " ?"}
                    </span>
                    <span className="font-mono text-neutral-400">
                      {label.frame_idx?.toLocaleString()}
                    </span>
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
