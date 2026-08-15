"use client";

/**
 * Keeps the overlay supplied with the window of footage the playhead is in.
 *
 * Fetched in aligned chunks rather than whole. Video 01 alone carries 22,447
 * detections and video 301 carries 29,999; one response holding all of them is
 * about a megabyte of JSON to draw two hundred frames from, and the API refuses
 * a window wider than 6,000 frames for the same reason.
 *
 * Chunks are cached per video for the life of the page. An analyst scrubs back
 * and forth over the same rally repeatedly, so a cache that forgets would
 * re-fetch the same window several times a minute.
 *
 * **The current window is derived from the cache during render rather than
 * copied into state.** Mirroring it into a `useState` and syncing with an
 * effect is the cascading render React warns about, and it also introduces a
 * frame where the state holds the previous chunk while `key` already names the
 * next one, which would draw one part of the footage over another.
 */

import { useEffect, useState } from "react";

import { api, type BallTrack } from "@/lib/api";
import { CHUNK_FRAMES, chunkIndexFor, chunkRange } from "@/lib/overlay";

/** A window that was asked for and refused. Distinct from one not yet asked. */
const FAILED = "failed" as const;

type CacheEntry = BallTrack | typeof FAILED;

export function useBallTrack(videoId: string | null, frame: number) {
  // State rather than a ref, because the current window is read during render
  // and a ref read there is not safe under the React compiler. Replaced
  // immutably so the read is of a value React knows changed.
  const [cache, setCache] = useState<ReadonlyMap<string, CacheEntry>>(new Map());

  const index = chunkIndexFor(frame);
  const key = videoId ? `${videoId}:${index}` : null;

  const entry = key ? cache.get(key) : undefined;
  const track = entry && entry !== FAILED ? entry : null;
  // A key with no entry at all is exactly a window still in flight; one that
  // failed is not loading and will not be retried on this page.
  const loading = key !== null && entry === undefined;

  useEffect(() => {
    if (!videoId || key === null || cache.has(key)) return;

    let cancelled = false;
    const { from, to } = chunkRange(index);
    const remember = (value: CacheEntry) => {
      if (cancelled) return;
      setCache((previous) => new Map(previous).set(key, value));
    };

    api.ballTrack(videoId, from, to).then(remember, () => {
      // A missing window is not worth breaking the page over: the video, the
      // timeline and the rally list are all usable without the overlay. It must
      // not fall back to a neighbouring chunk, which would draw one part of the
      // footage over another.
      remember(FAILED);
    });

    return () => {
      cancelled = true;
    };
  }, [videoId, key, index, cache]);

  return { track, loading, chunkFrames: CHUNK_FRAMES };
}
