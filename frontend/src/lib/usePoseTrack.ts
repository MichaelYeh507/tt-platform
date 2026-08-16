"use client";

/**
 * Keeps the skeleton overlay supplied with the window the playhead is in.
 *
 * Deliberately identical in shape to `useBallTrack`, chunked and cached for
 * the same reasons it documents: an analyst scrubs the same rally repeatedly,
 * and one response for a whole video is a megabyte of JSON. The two hooks
 * stay separate rather than parameterised because their payload types differ
 * and a union here would buy nothing but casts.
 */

import { useEffect, useState } from "react";

import { api, type PoseTrack } from "@/lib/api";
import { CHUNK_FRAMES, chunkIndexFor, chunkRange } from "@/lib/overlay";

/** A window that was asked for and refused. Distinct from one not yet asked. */
const FAILED = "failed" as const;

type CacheEntry = PoseTrack | typeof FAILED;

export function usePoseTrack(videoId: string | null, frame: number, enabled = true) {
  const [cache, setCache] = useState<ReadonlyMap<string, CacheEntry>>(new Map());

  const index = chunkIndexFor(frame);
  const key = videoId && enabled ? `${videoId}:${index}` : null;

  const entry = key ? cache.get(key) : undefined;
  const track = entry && entry !== FAILED ? entry : null;
  const loading = key !== null && entry === undefined;

  useEffect(() => {
    if (!videoId || key === null || cache.has(key)) return;

    let cancelled = false;
    const { from, to } = chunkRange(index);
    const remember = (value: CacheEntry) => {
      if (cancelled) return;
      setCache((previous) => new Map(previous).set(key, value));
    };

    api.poseTrack(videoId, from, to).then(remember, () => {
      // A missing window is not worth breaking the page over, and it must not
      // fall back to a neighbouring chunk.
      remember(FAILED);
    });

    return () => {
      cancelled = true;
    };
  }, [videoId, key, index, cache]);

  return { track, loading, chunkFrames: CHUNK_FRAMES };
}
