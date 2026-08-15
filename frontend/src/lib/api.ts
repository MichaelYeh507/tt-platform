"use client";

/**
 * The backend, typed.
 *
 * Every call carries the Supabase access token as a bearer. The backend
 * verifies it and applies the identity to the Postgres session, so an expired
 * or absent token arrives as a 401 rather than as an empty result. That
 * distinction matters here: a silent empty list looks like a labeler with no
 * work, and would be indistinguishable from being signed out.
 *
 * These types mirror `backend/src/api/schemas.py`. Note what is absent: nothing
 * on any labeling response can carry a detection, a rally span or a bounce.
 * Hard rule 6 says the UI does not render model predictions while a set is
 * open, and the shape is what enforces it, so this file has nowhere to put one.
 */

import { getSupabase } from "@/lib/supabase";
import type { Claim } from "@/lib/claim";

const base = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export type LabelTarget =
  | "rally_boundary"
  | "bounce"
  | "stroke_side"
  | "ball_position";

/** Hard rule 10: a boundary is one event, a start or an end, not a rally. */
export type BoundaryKind = "start" | "end";

export interface LabelSet {
  id: string;
  name: string;
  target: LabelTarget;
  protocol_note: string;
  origin: string;
  source_ref: string | null;
  frozen_at: string | null;
  created_at: string;
}

export interface Label {
  id: string;
  label_set_id: string;
  video_id: string;
  frame_idx: number | null;
  payload: {
    kind?: BoundaryKind;
    replay?: boolean;
    /** A service let: the ball was in play and the point is replayed. */
    let?: boolean;
  } & Record<string, unknown>;
  ambiguous: boolean;
  note: string | null;
  labeled_at: string;
}

export interface Video {
  id: string;
  source_ref: string;
  manifest_key: string | null;
  fps: number | null;
  width: number | null;
  height: number | null;
  frame_count: number | null;
  in_tthq_split: string | null;
  /** Frames below this were rally segmentation's development set. */
  first_labelable_frame: number;
  development_reason: string | null;
}

/** A count against a seeded threshold. Never a rate: hard rule 1. */
export interface GateProgress {
  metric: string;
  have: number;
  need: number;
  rationale: string;
}

export interface LabelSetProgress {
  label_set_id: string;
  target: LabelTarget;
  frozen: boolean;
  total_labels: number;
  ambiguous_labels: number;
  /** Boundaries of a replay, which cannot move a rally gate. */
  replay_labels: number;
  /** Everything that is not a replay. This is what `gates[].have` counts. */
  rally_labels: number;
  by_video: Record<string, number>;
  gates: GateProgress[];
}

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function token(): Promise<string> {
  const { data } = await getSupabase().auth.getSession();
  const value = data.session?.access_token;
  if (!value) throw new ApiError(401, "not signed in");
  return value;
}

async function request<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(`${base}${path}`, {
    ...init,
    headers: {
      ...(init.headers ?? {}),
      Authorization: `Bearer ${await token()}`,
      ...(init.body ? { "Content-Type": "application/json" } : {}),
    },
  });

  if (!response.ok) {
    // FastAPI puts the reason in `detail`, and for the cases a labeler will
    // actually hit, a frozen set or a development frame, that text is the
    // explanation rather than a code. Surfacing it verbatim is deliberate.
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      if (typeof body?.detail === "string") detail = body.detail;
      else if (Array.isArray(body?.detail) && body.detail[0]?.msg) {
        detail = body.detail[0].msg;
      }
    } catch {
      // Not JSON. Keep the status line.
    }
    throw new ApiError(response.status, detail);
  }

  return response.status === 204 ? (undefined as T) : response.json();
}

export const api = {
  listVideos: () => request<Video[]>("/videos"),

  /**
   * Every row in `eval_runs`, each gated on its own denominator.
   *
   * The response is the `Claim` union from `lib/claim.ts`, which mirrors
   * `MeasuredClaimOut | GatedClaimOut` on the backend. A stratum below its gate
   * arrives as the gated shape carrying its own count, so there is nothing here
   * to un-gate client side even by mistake.
   */
  listClaims: (metric?: string) =>
    request<Claim[]>(
      metric ? `/evidence/claims?metric=${encodeURIComponent(metric)}` : "/evidence/claims",
    ),

  /** One claim per seeded gate, pooled. Includes the gates with no rows. */
  headlineClaims: () => request<Claim[]>("/evidence/headline"),

  listLabelSets: (target?: LabelTarget) =>
    request<LabelSet[]>(
      target ? `/label-sets?target=${encodeURIComponent(target)}` : "/label-sets",
    ),

  createLabelSet: (body: {
    name: string;
    target: LabelTarget;
    protocol_note: string;
  }) =>
    request<LabelSet>("/label-sets", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  getLabelSet: (id: string) => request<LabelSet>(`/label-sets/${id}`),

  listLabels: (id: string, videoId?: string) =>
    request<Label[]>(
      videoId
        ? `/label-sets/${id}/labels?video_id=${encodeURIComponent(videoId)}`
        : `/label-sets/${id}/labels`,
    ),

  appendLabel: (
    id: string,
    body: {
      video_id: string;
      frame_idx: number;
      payload: Record<string, unknown>;
      ambiguous?: boolean;
      note?: string | null;
    },
  ) =>
    request<Label>(`/label-sets/${id}/labels`, {
      method: "POST",
      body: JSON.stringify(body),
    }),

  deleteLabel: (id: string, labelId: string) =>
    request<void>(`/label-sets/${id}/labels/${labelId}`, { method: "DELETE" }),

  progress: (id: string) =>
    request<LabelSetProgress>(`/label-sets/${id}/progress`),

  freeze: (id: string) =>
    request<{
      label_set_id: string;
      frozen_at: string;
      total_labels: number;
      message: string;
    }>(`/label-sets/${id}/freeze`, { method: "POST" }),

  /**
   * A URL a `<video>` element can load.
   *
   * The element cannot send an Authorization header, so the backend issues a
   * short lived ticket that names one video and can do nothing else. The
   * access token itself never enters a URL, because a URL ends up in logs,
   * history and referrers and the token is good for an hour across the whole
   * API.
   */
  mediaUrl: async (videoId: string) => {
    const ticket = await request<{ url: string; expires_in_s: number }>(
      `/videos/${videoId}/media-ticket`,
      { method: "POST" },
    );
    return `${base}${ticket.url}`;
  },
};
