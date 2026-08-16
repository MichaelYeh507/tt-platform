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

/**
 * One broadcast. Its videos are the cuts taken from it.
 *
 * `event_name`, `played_on` and the players are null across the whole corpus.
 * TTHQ publishes video ids rather than fixtures, so the UI shows what is known
 * and leaves the rest out rather than inventing a scoreboard.
 */
export interface Match {
  id: string;
  title: string;
  event_name: string | null;
  played_on: string | null;
  created_at: string;
  video_count: number;
  rally_count: number;
  bounce_count: number;
  trajectory_count: number;
  frame_count: number | null;
  /** The source video's own thumbnail on its host's CDN, or null. Hotlinked;
      nothing is stored, which is what keeps hard rule 4 out of this field. */
  thumbnail_url: string | null;
  /** The players the source title names, with their side of the ' vs '.
      Empty when the title named nobody. */
  players: PlayerInMatch[];
}

export interface PlayerInMatch {
  id: string;
  full_name: string;
  /** 1 or 2: the side of the ' vs ' in the source title. */
  title_side: number;
  portrait_thumb_url: string | null;
}

export interface VideoInMatch {
  id: string;
  source_ref: string;
  manifest_key: string | null;
  fps: number | null;
  frame_count: number | null;
  duration_s: number | null;
  in_tthq_split: string | null;
  rally_count: number;
  /** Its frame 0 is not the source's frame 0. See `fetch.py`. */
  is_range_cut: boolean;
}

export interface Rally {
  id: string;
  video_id: string;
  source_ref: string;
  start_frame: number;
  end_frame: number;
  shot_count: number | null;
  source: string;
  fps: number | null;
  bounce_count: number;
  has_trajectory: boolean;
  /**
   * The segmented span, about 0.66 s shorter than a coach would describe the
   * same rally. See `lib/rally.ts`, which holds the measured constants and the
   * decision about when to add them back.
   */
  duration_s: number | null;
}

export interface MatchDetail {
  match: Match;
  videos: VideoInMatch[];
  rallies: Rally[];
}

export interface TrajectoryPoint {
  t: number;
  x: number;
  y: number;
  z: number;
  frame: number | null;
}

export interface Trajectory {
  id: string;
  rally_id: string;
  source_ref: string;
  start_frame: number;
  points: TrajectoryPoint[];
  /** Points beneath the floor. Not clipped away; drawn and counted. */
  n_below_floor: number;
  n_points: number;
  /**
   * This rally's detected bounce frames, in order. The viewer breaks the
   * drawn line at these real contacts and at frame gaps, so a detector jump
   * renders as a stray point rather than a false stroke. The points are
   * untouched: this changes what gets connected, never what exists.
   */
  bounce_frames: number[];
  /**
   * The same contacts with their measured table placements, in the signed
   * table centred frame the points use. The illustrative fit pins its arcs
   * to these; x and y are null when the contact carried no placement.
   */
  bounces: { frame: number; x: number | null; y: number | null }[];
}

/**
 * Reconstructed paths and how many of their points cannot be real.
 *
 * Measured 2026-08-14: 22.6 percent of points sit below z = 0 and 215 of 242
 * paths contain at least one. Totals are over the whole match, not the returned
 * slice, so changing `limit` cannot change the rate shown.
 */
export interface TrajectorySet {
  trajectories: Trajectory[];
  table_length_m: number;
  table_width_m: number;
  table_height_m: number;
  n_points: number;
  n_below_floor: number;
  n_below_table: number;
  n_outside_footprint: number;
  n_trajectories_with_sub_floor: number;
}

/** Where the detector put the ball on one frame, in source pixels. */
export interface BallPoint {
  frame_idx: number;
  x_px: number;
  y_px: number;
}

/**
 * A bounce, and the pixel to draw it at when one is knowable.
 *
 * `x_px` is null when the bounce frame carries no detection. The bounce is
 * found in 3D and lives in table metres; the image position comes from an
 * observation of the ball, so with no observation there is no position. The
 * mark still arrives, because a bounce that cannot be placed is not the same
 * thing as a bounce that did not happen.
 */
export interface BounceMark {
  frame_idx: number;
  x_m: number | null;
  y_m: number | null;
  side: string | null;
  x_px: number | null;
  y_px: number | null;
}

/**
 * One window of per frame ball positions, for the overlay on the footage.
 *
 * **`n_frames_with_a_point` and `n_frames_requested` must not be divided.**
 * Their ratio is how much of the window the detector emitted a position for,
 * and it reads as `ball_detection_rate`, which is a different question: whether
 * an emitted position is correct. That one needs 500 labeled frames, has zero,
 * and is gated. The UI shows the two counts side by side and says which is
 * which.
 */
export interface BallTrack {
  video_id: string;
  source_ref: string;
  fps: number | null;
  width: number | null;
  height: number | null;
  from_frame: number;
  to_frame: number;
  points: BallPoint[];
  bounces: BounceMark[];
  n_frames_requested: number;
  n_frames_with_a_point: number;
  n_bounces_without_a_pixel: number;
  /** How many detect runs the window drew from. More than one is provenance. */
  n_jobs: number;
  /**
   * The newest calibration's 3x3 homography, image pixels to table metres on
   * the playing surface plane, or null when the video has no calibration.
   * The table plane trace projects the 2D track through it.
   */
  homography: number[][] | null;
}

/**
 * One person on one frame, as the pose model emitted them.
 *
 * `keypoints` is 17 entries of `[x_px, y_px, heatmap_score]` in COCO order.
 * The heatmap score is **not a probability**: unbounded, sometimes negative,
 * and untransformed on purpose. Nothing here thresholds it, because which
 * joints to draw at which score is a display decision nothing has measured.
 */
export interface PosePerson {
  person_idx: number;
  score: number;
  keypoints: [number, number, number][];
}

export interface PoseFrame {
  frame_idx: number;
  people: PosePerson[];
}

/**
 * One window of per frame poses, for the skeleton overlay.
 *
 * Same contract as `BallTrack`: an absent frame stays absent, and
 * `n_frames_with_a_pose` over `n_frames_requested` is coverage of what the
 * model emitted, never divided, because a ratio here would read as an
 * accuracy nothing has measured (`stroke_side_accuracy` is gated at 200
 * labels with zero).
 */
export interface PoseTrack {
  video_id: string;
  source_ref: string;
  fps: number | null;
  width: number | null;
  height: number | null;
  from_frame: number;
  to_frame: number;
  frames: PoseFrame[];
  n_frames_requested: number;
  n_frames_with_a_pose: number;
  n_people: number;
  n_jobs: number;
}

/** A shape with the count it was taken over. There is no variant without n. */
export interface Distribution {
  n: number;
  bins: { lo: number; hi: number; count: number }[];
  p50: number | null;
  p95: number | null;
  minimum: number | null;
  maximum: number | null;
  unit: string;
}

export interface Heatmap {
  grid_x: number;
  grid_y: number;
  table_length_m: number;
  table_width_m: number;
  cells: { ix: number; iy: number; count: number }[];
  n: number;
  /** Excluded rather than clamped, per spec section 12 test 4. */
  n_excluded_off_table: number;
  n_missing_coordinates: number;
  max_cell: number;
}

export interface StrokeSplit {
  n: number;
  by_side: Record<string, number>;
}

export interface MatchAnalytics {
  match_id: string;
  rally_length: Distribution;
  bounce_placement: Heatmap;
  /**
   * Median inter-frame speed per trajectory. The one distribution here that
   * nothing validates, shipped by a recorded decision of 2026-08-14. Named for
   * what it measures rather than "ball speed", because the median across an arc
   * is weighted toward its slow phases and is not peak stroke speed.
   */
  in_flight_speed: Distribution;
  stroke_split: StrokeSplit;
  /** The claims that qualify the shapes above. Mostly gated, honestly. */
  claims: Claim[];
  /**
   * Keys on this payload that no measurement backs. Sent by the server rather
   * than hardcoded in the UI, so the disclosure cannot drift away from the data
   * it is about.
   */
  unvalidated: string[];
}

export interface Job {
  id: string;
  video_id: string;
  source_ref: string;
  kind: string;
  status: string;
  model_name: string | null;
  /** A duration without its hardware and region is not comparable. */
  hardware: string | null;
  db_region: string | null;
  started_at: string | null;
  finished_at: string | null;
  wall_clock_s: number | null;
  compute_s: number | null;
  /**
   * The distribution, together. A total alone cannot tell a uniform slowdown
   * from one stall, which is how a 2.2x throughput gap once sat unexplained.
   */
  compute_n: number | null;
  compute_p50_ms: number | null;
  compute_p95_ms: number | null;
  compute_max_ms: number | null;
  peak_mem_mb: number | null;
  peak_mem_source: string | null;
  error: string | null;
}

export interface KindSummary {
  kind: string;
  n_total: number;
  n_succeeded: number;
  n_failed: number;
  n_running: number;
  n_queued: number;
  wall_clock_s: number | null;
  median_p50_ms: number | null;
}

export interface JobsView {
  jobs: Job[];
  by_kind: KindSummary[];
  n_total: number;
  n_failed: number;
  total_wall_clock_s: number;
  hardware: string[];
  regions: string[];
}

export interface Player {
  id: string;
  full_name: string;
  handedness: string | null;
  match_count: number;
  /** The portrait citation chain: a source document that names the player,
      its image hotlinked at render time. Nothing stored beyond the citation. */
  portrait_thumb_url: string | null;
  portrait_source_url: string | null;
  portrait_source_label: string | null;
  /** 'left' | 'right' | 'full': which part of the image shows them. */
  portrait_side: string | null;
  /** False until the owner has confirmed the face against corpus footage. */
  portrait_confirmed: boolean;
  /** Set at portrait confirmation: the headshot is this id's photo on WTT's
      CDN, so confirming the face confirmed the id. */
  ittf_id: string | null;
}

export interface PlayerDetail {
  player: Player;
  /** The matches whose source titles name this player. */
  matches: Match[];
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

  listMatches: () => request<Match[]>("/matches"),

  getMatch: (id: string) => request<MatchDetail>(`/matches/${id}`),

  getMatchAnalytics: (id: string) =>
    request<MatchAnalytics>(`/matches/${id}/analytics`),

  getTrajectories: (id: string, limit = 60) =>
    request<TrajectorySet>(`/matches/${id}/trajectories?limit=${limit}`),

  /**
   * Per frame ball positions over one window of a video, for the overlay.
   *
   * Fetched in aligned chunks rather than whole: video 01 alone carries 22,148
   * detections, and a single response holding all of them would be a megabyte
   * of JSON to draw two hundred frames from.
   */
  ballTrack: (videoId: string, fromFrame: number, toFrame: number) =>
    request<BallTrack>(
      `/videos/${videoId}/ball-track?from_frame=${fromFrame}&to_frame=${toFrame}`,
    ),

  poseTrack: (videoId: string, fromFrame: number, toFrame: number) =>
    request<PoseTrack>(
      `/videos/${videoId}/pose-track?from_frame=${fromFrame}&to_frame=${toFrame}`,
    ),

  listJobs: (status?: string) =>
    request<JobsView>(
      status ? `/jobs?status=${encodeURIComponent(status)}` : "/jobs",
    ),

  listPlayers: () => request<Player[]>("/players"),

  getPlayer: (id: string) => request<PlayerDetail>(`/players/${id}`),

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
