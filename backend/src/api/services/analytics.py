"""Distributions over what the pipeline produced, each with its own n.

**Nothing here is a rate, and that is why nothing here is gated.** A rally length
histogram is a count per bin over 242 produced rallies; a bounce heatmap is a
count per cell over the bounces that landed on the table. Migration 0003 states
the rule these follow: "a percentile without the count it was taken over is a
number without a denominator, and this project does not ship those". So every
distribution below carries its n and its exclusions, and a caller cannot receive
one without them.

**What is gated is the accuracy of the thing being distributed, and that travels
alongside.** Spec section 12 says the shot density heatmap "inherits bounce
accuracy; disclosed", and bounce accuracy has no labels at all, so the heatmap
ships with a gated `bounce_placement_rate` claim beside it rather than
unqualified. The rally length histogram ships beside the two measured rally
boundary claims, because spans drawn by a segmenter with 0.465 recall are not the
same object as spans a human marked, and a reader deciding how much to trust the
shape needs both figures in view.

**Off table bounces are excluded, never clamped.** Spec section 12 test 4, and
`calibration.is_on_table` is the single implementation. A clamped bounce is a
fabricated observation sitting in an edge cell and it biases exactly the
placement splits the heatmap exists to show. The count of exclusions is reported
rather than quietly dropped: 31 of 167 as of 2026-08-14.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import psycopg

from src.api.services.calibration import (
    TABLE_HEIGHT,
    TABLE_LENGTH,
    TABLE_WIDTH,
    is_on_table,
)

# The heatmap grid. Six by three is a deliberate ceiling rather than a
# resolution choice: 136 on-table bounces over 18 cells is a mean of 7.6 per
# cell, and a finer grid would render mostly-empty cells that read as measured
# zeros. Spec section 12 test 4 talks about thirds, and this is thirds across
# the width with each half of the length split into three.
GRID_X = 6
GRID_Y = 3


@dataclass(frozen=True)
class Bin:
    lo: float
    hi: float
    count: int


@dataclass(frozen=True)
class Distribution:
    """A shape, with the count it was taken over. Never without."""

    n: int
    bins: list[Bin]
    p50: Optional[float]
    p95: Optional[float]
    minimum: Optional[float]
    maximum: Optional[float]
    unit: str


@dataclass(frozen=True)
class HeatCell:
    ix: int
    iy: int
    count: int


@dataclass(frozen=True)
class Heatmap:
    grid_x: int
    grid_y: int
    table_length_m: float
    table_width_m: float
    cells: list[HeatCell]
    # On the table, and therefore in a cell.
    n: int
    # Off the table, and therefore in no cell. Reported, not dropped silently.
    n_excluded_off_table: int
    n_missing_coordinates: int
    max_cell: int


def _percentile(ordered: list[float], q: float) -> Optional[float]:
    """Nearest rank, matching `worker.handlers.compute_stats`.

    Same method as the job percentiles rather than a second convention, so two
    percentiles in this product mean the same thing.
    """
    if not ordered:
        return None
    rank = max(1, min(len(ordered), int(q * len(ordered) + 0.9999)))
    return ordered[rank - 1]


def rally_length_distribution(
    cur: psycopg.Cursor, match_id: str, bin_width_s: float = 1.0
) -> Distribution:
    """Rally durations in seconds, as segmented.

    Durations are computed per video, because fps differs across sources (30 on
    video 03, 50 elsewhere) and a frame span means a different duration in each.
    Binning frame spans directly would put a 30 fps rally and a 50 fps rally of
    the same real length in different bins.

    These are the segmented spans, racket strike to last contact, which run about
    0.66 s shorter than a coach would describe the same rally. The display layer
    holds that constant; this reports what was produced.
    """
    cur.execute(
        """
        select (r.end_frame - r.start_frame)::numeric / v.fps
          from rallies r
          join videos v on v.id = r.video_id
         where v.match_id = %s and v.fps is not null and v.fps > 0
         order by 1
        """,
        (match_id,),
    )
    values = [float(row[0]) for row in cur.fetchall()]

    if not values:
        return Distribution(
            n=0, bins=[], p50=None, p95=None, minimum=None, maximum=None,
            unit="seconds",
        )

    top = max(values)
    # Enough bins to contain the longest rally, so a duration landing exactly on
    # a boundary has a bin to go in. Bins are half open, [lo, hi), throughout: a
    # 4.00 s rally with one second bins belongs in [4, 5), and an earlier version
    # that stopped the edges at `top` put it in [3, 4) instead, which moved every
    # boundary-exact value down one bin.
    bin_count = int(top // bin_width_s) + 1

    bins = []
    for index in range(bin_count):
        lo = index * bin_width_s
        hi = lo + bin_width_s
        bins.append(
            Bin(lo=lo, hi=hi, count=sum(1 for v in values if lo <= v < hi))
        )

    return Distribution(
        n=len(values),
        bins=bins,
        p50=_percentile(values, 0.50),
        p95=_percentile(values, 0.95),
        minimum=values[0],
        maximum=values[-1],
        unit="seconds",
    )


def bounce_heatmap(cur: psycopg.Cursor, match_id: str) -> Heatmap:
    """Where bounces landed, in table coordinates, off table ones excluded.

    The coordinate frame is centred on the net, not cornered: `x` runs from
    -1.37 to +1.37 along the length and `y` from -0.7625 to +0.7625 across the
    width, which is the frame `calibration.KEYPOINTS_3D` defines and the frame
    `handlers.py` writes when it calls a bounce near or far on the sign of x.
    """
    cur.execute(
        """
        select b.x_m, b.y_m
          from bounces b
          join rallies r on r.id = b.rally_id
          join videos v on v.id = r.video_id
         where v.match_id = %s
        """,
        (match_id,),
    )
    rows = cur.fetchall()

    missing = sum(1 for x, y in rows if x is None or y is None)
    points = [(float(x), float(y)) for x, y in rows if x is not None and y is not None]

    counts: dict[tuple[int, int], int] = {}
    on_table = 0
    off_table = 0

    if points:
        inside = is_on_table(points)
        for (x, y), keep in zip(points, inside):
            if not keep:
                # Excluded, not clamped. A clamped bounce is a fabricated
                # observation in an edge cell.
                off_table += 1
                continue
            on_table += 1
            # Shift the centred frame to [0, 1) before binning.
            fx = (x + TABLE_LENGTH / 2) / TABLE_LENGTH
            fy = (y + TABLE_WIDTH / 2) / TABLE_WIDTH
            ix = min(GRID_X - 1, max(0, int(fx * GRID_X)))
            iy = min(GRID_Y - 1, max(0, int(fy * GRID_Y)))
            counts[(ix, iy)] = counts.get((ix, iy), 0) + 1

    cells = [
        HeatCell(ix=ix, iy=iy, count=counts.get((ix, iy), 0))
        for iy in range(GRID_Y)
        for ix in range(GRID_X)
    ]

    return Heatmap(
        grid_x=GRID_X,
        grid_y=GRID_Y,
        table_length_m=TABLE_LENGTH,
        table_width_m=TABLE_WIDTH,
        cells=cells,
        n=on_table,
        n_excluded_off_table=off_table,
        n_missing_coordinates=missing,
        max_cell=max(counts.values()) if counts else 0,
    )


def in_flight_speed_distribution(
    cur: psycopg.Cursor, match_id: str, bin_width: float = 2.0
) -> Distribution:
    """Median inter-frame speed within each trajectory, one value per rally.

    **This quantity has no ground truth and ships anyway, by a decision recorded
    in PROJECT-STATE on 2026-08-14.** It is the one number on this surface that
    nothing checks. Everything below is the reason it is shaped the way it is.

    **Why the median per trajectory and not the raw inter-frame speeds.** The raw
    speeds are unusable: over 27,381 samples from the 242 trajectories, 8.8
    percent exceed 40 m/s and 791 exceed 100 m/s against a fastest recorded smash
    of about 33 m/s, topping out at 302.94 m/s. Position noise amplifies under
    differentiation while a constant depth bias would cancel, and the measurement
    says the amplification wins. A median over one arc suppresses those spikes:
    the per trajectory figures run 0.8 to 20.31 m/s with a median of 5.63.

    **Why the name is not "ball speed".** The median across an arc is dominated
    by its slow phases, near the apex and near the contacts, rather than by the
    fast flight between them. Elite drives run 10 to 20 m/s and this statistic
    centres at 5.6, which is the signature of that weighting rather than of slow
    play. It is a real quantity; it is not how hard the ball was hit, and calling
    it speed invites exactly that reading.

    **What it agrees with, and what that is worth.** PROJECT-STATE records a 2D
    path speed measured on video 10 for an unrelated purpose at a median of
    5.12 m/s inside annotated rallies. Two methods landing within 0.5 m/s is a
    consistency check and is the strongest thing that can be said here. It is not
    validation: the same passage records that 5.12 failed the one test it was put
    to, separating live play from slow motion replay at 5.12 against 4.14 with
    distributions that "overlap almost completely".

    **What validating it would take**, so the gap is a task rather than a shrug:
    an external speed reference, realistically radar against self filmed footage.
    Speed cannot be labeled by eye the way a boundary or a bounce can, which is
    why no gate was seeded for it and why seeding one now would create a
    threshold with no path to a denominator.
    """
    cur.execute(
        """
        select t.points
          from trajectories t
          join rallies r on r.id = t.rally_id
          join videos v on v.id = r.video_id
         where v.match_id = %s
        """,
        (match_id,),
    )

    medians: list[float] = []
    for (points,) in cur.fetchall():
        speeds = _inter_frame_speeds(points or [])
        if speeds:
            medians.append(_median(speeds))

    if not medians:
        return Distribution(
            n=0, bins=[], p50=None, p95=None, minimum=None, maximum=None,
            unit="m/s (median in flight, unvalidated)",
        )

    medians.sort()
    top = medians[-1]
    bin_count = int(top // bin_width) + 1
    bins = [
        Bin(
            lo=i * bin_width,
            hi=(i + 1) * bin_width,
            count=sum(
                1 for v in medians if i * bin_width <= v < (i + 1) * bin_width
            ),
        )
        for i in range(bin_count)
    ]

    return Distribution(
        n=len(medians),
        bins=bins,
        p50=_percentile(medians, 0.50),
        p95=_percentile(medians, 0.95),
        minimum=medians[0],
        maximum=top,
        unit="m/s (median in flight, unvalidated)",
    )


def _inter_frame_speeds(points: list) -> list[float]:
    """Speed between consecutive reconstructed positions, in metres per second.

    Points carry `t` in seconds alongside `frame`, so this does not need fps.
    A non positive step is skipped rather than divided by.
    """
    speeds = []
    for a, b in zip(points, points[1:]):
        try:
            dt = float(b["t"]) - float(a["t"])
            if dt <= 0:
                continue
            dx = float(b["x"]) - float(a["x"])
            dy = float(b["y"]) - float(a["y"])
            dz = float(b["z"]) - float(a["z"])
        except (KeyError, TypeError, ValueError):
            # A malformed point is skipped, not defaulted to zero: a zero speed
            # is an observation and a missing coordinate is not.
            continue
        speeds.append((dx * dx + dy * dy + dz * dz) ** 0.5 / dt)
    return speeds


def _median(values: list[float]) -> float:
    ordered = sorted(values)
    n = len(ordered)
    mid = n // 2
    if n % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2.0


@dataclass(frozen=True)
class TrajectoryPoint:
    t: float
    x: float
    y: float
    z: float
    frame: Optional[int]


@dataclass(frozen=True)
class Trajectory:
    id: str
    rally_id: str
    source_ref: str
    start_frame: int
    points: list[TrajectoryPoint]
    # Points below z = 0, which is beneath the floor the players stand on. A
    # physical impossibility, countable without any ground truth.
    n_below_floor: int
    n_points: int
    # Frame indices of this rally's detected bounces, in order. The viewer
    # breaks the drawn line at these contacts, so a detector jump renders as a
    # stray point rather than a false stroke across the scene. The points
    # themselves are untouched: this changes what gets connected, not what
    # exists. Added 2026-08-15.
    bounce_frames: list[int] = field(default_factory=list)
    # The same contacts with their measured table placements, in the signed
    # table centred frame the trajectory points use (the bounce handler writes
    # "near" for x_m < 0, so the sign convention is load bearing and shared).
    # The illustrative fit pins its arcs to these instead of guessing a
    # meeting point from noisy neighbours. Added 2026-08-15, later.
    bounces: list["TrajectoryBounce"] = field(default_factory=list)


@dataclass(frozen=True)
class TrajectoryBounce:
    frame: int
    x: Optional[float]
    y: Optional[float]


@dataclass(frozen=True)
class TrajectorySet:
    trajectories: list[Trajectory]
    table_length_m: float
    table_width_m: float
    table_height_m: float
    n_points: int
    n_below_floor: int
    n_below_table: int
    n_outside_footprint: int
    n_trajectories_with_sub_floor: int


def trajectories_in(cur: psycopg.Cursor, match_id: str,
                    limit: int = 60) -> TrajectorySet:
    """Reconstructed 3D paths, with a count of how many are impossible.

    **The counts are the point of this function, not a footnote to it.** Measured
    2026-08-14 over all 242 trajectories: 22.6 percent of reconstructed points
    sit below z = 0, which is under the floor, and 215 of 242 paths contain at
    least one. That is not an accuracy figure and needs no ground truth to
    establish; a point below the floor is wrong on its own terms.

    **Nothing is clipped to the plausible region.** A viewer that dropped the sub
    floor points would render a clean arc and would be substituting appearance
    for measurement. They are returned, drawn, and counted.

    `limit` caps how many paths a single response carries, because a match can
    hold 129 of them at a median 97 points each and the largest runs to 608. It
    truncates the list and never a path: a partial arc would misrepresent the
    shape of the thing being judged.
    """
    cur.execute(
        """
        select t.id, t.rally_id, v.source_ref, r.start_frame, t.points
          from trajectories t
          join rallies r on r.id = t.rally_id
          join videos v on v.id = r.video_id
         where v.match_id = %s
         order by v.source_ref, r.start_frame
         limit %s
        """,
        (match_id, limit),
    )

    rows = cur.fetchall()

    # Each rally's bounces, one query for the page rather than one per path.
    # The viewer splits drawn lines at these contacts, and the illustrative
    # fit pins its arcs to the measured placements; see Trajectory.
    bounces_by_rally: dict[str, list[TrajectoryBounce]] = {}
    rally_ids = [str(row[1]) for row in rows]
    if rally_ids:
        cur.execute(
            "select rally_id, frame_idx, x_m, y_m from bounces "
            "where rally_id = any(%s::uuid[]) order by rally_id, frame_idx",
            (rally_ids,),
        )
        for rally_id, frame_idx, x_m, y_m in cur.fetchall():
            bounces_by_rally.setdefault(str(rally_id), []).append(
                TrajectoryBounce(
                    frame=int(frame_idx),
                    x=float(x_m) if x_m is not None else None,
                    y=float(y_m) if y_m is not None else None,
                )
            )

    trajectories: list[Trajectory] = []
    for row in rows:
        points = []
        below = 0
        for raw in row[4] or []:
            try:
                point = TrajectoryPoint(
                    t=float(raw["t"]), x=float(raw["x"]),
                    y=float(raw["y"]), z=float(raw["z"]),
                    frame=raw.get("frame"),
                )
            except (KeyError, TypeError, ValueError):
                continue
            if point.z < 0:
                below += 1
            points.append(point)

        rally_bounces = bounces_by_rally.get(str(row[1]), [])
        trajectories.append(
            Trajectory(
                id=str(row[0]), rally_id=str(row[1]), source_ref=row[2],
                start_frame=row[3], points=points,
                n_below_floor=below, n_points=len(points),
                bounce_frames=[b.frame for b in rally_bounces],
                bounces=rally_bounces,
            )
        )

    # Totals over the whole match rather than over the truncated list, so the
    # rate a reader sees is the match's rate and not the page's.
    cur.execute(
        """
        select count(*) filter (where (p->>'z')::numeric < 0),
               count(*) filter (where (p->>'z')::numeric < %s),
               count(*) filter (
                 where abs((p->>'x')::numeric) > %s
                    or abs((p->>'y')::numeric) > %s
               ),
               count(*)
          from trajectories t
          join rallies r on r.id = t.rally_id
          join videos v on v.id = r.video_id
          cross join lateral jsonb_array_elements(t.points) as p
         where v.match_id = %s
        """,
        (TABLE_HEIGHT, TABLE_LENGTH / 2, TABLE_WIDTH / 2, match_id),
    )
    below_floor, below_table, outside, total = cur.fetchone()

    cur.execute(
        """
        select count(*) from trajectories t
          join rallies r on r.id = t.rally_id
          join videos v on v.id = r.video_id
         where v.match_id = %s
           and exists (
             select 1 from jsonb_array_elements(t.points) as p
              where (p->>'z')::numeric < 0
           )
        """,
        (match_id,),
    )
    with_sub_floor = cur.fetchone()[0]

    return TrajectorySet(
        trajectories=trajectories,
        table_length_m=TABLE_LENGTH,
        table_width_m=TABLE_WIDTH,
        table_height_m=TABLE_HEIGHT,
        n_points=total or 0,
        n_below_floor=below_floor or 0,
        n_below_table=below_table or 0,
        n_outside_footprint=outside or 0,
        n_trajectories_with_sub_floor=with_sub_floor or 0,
    )


@dataclass(frozen=True)
class StrokeSplit:
    """Forehand against backhand, when there is anything to split.

    `strokes` holds zero rows as of 2026-08-14 because the classifier is not
    built, and `stroke_side_accuracy` has no labels behind it either. Both are
    reported: a count of nothing and a gate at zero of 200 say different things
    and a reader should see both.
    """

    n: int
    by_side: dict[str, int] = field(default_factory=dict)


def stroke_split(cur: psycopg.Cursor, match_id: str) -> StrokeSplit:
    cur.execute(
        """
        select s.side, count(*)
          from strokes s
          join rallies r on r.id = s.rally_id
          join videos v on v.id = r.video_id
         where v.match_id = %s
         group by s.side
        """,
        (match_id,),
    )
    by_side = {row[0] or "unknown": row[1] for row in cur.fetchall()}
    return StrokeSplit(n=sum(by_side.values()), by_side=by_side)
