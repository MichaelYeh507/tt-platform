"""The job queue as a reader sees it: cost, hardware, and failures.

Spec section 9 asks this surface for "queue, wall clock, hardware, failures".

**Every cost figure is reported as a distribution, never as a total alone.**
Migration 0003 is the argument: `compute_s` is a running sum, so 299 triplets at
265 ms and 298 at 265 ms plus one at 94 seconds produce the same figure and mean
opposite things. That is not hypothetical, it is how a 2.2x throughput gap sat
unexplained for a day. So `compute_p50_ms`, `compute_p95_ms` and `compute_max_ms`
travel together with `compute_n`, and a caller cannot get one without the others.

**Hardware and region travel with every row.** `wall_clock_s` includes database
round trips, so a job run against a distant database is partly measuring
geography: 76.6 ms median to us-west-2 against 15.2 ms to us-east-1, measured,
and the reason both projects were moved. A duration without its `hardware` and
`db_region` is not comparable to anything.

**This module computes no verdict about power state.** `PROJECT-STATE.md` records
the diagnostic, that the whole distribution shifts on battery with
`compute_max_ms` close to `compute_p50_ms` and a p50 near 780 ms on machine M1 is
an unplugged run rather than a result. Nothing in a job row records which it was,
the owner declined a `power_source` column on 2026-08-12, and inventing the
verdict here would be putting a guess where a measurement was refused. The
numbers are surfaced so a reader can apply the diagnostic themselves.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Optional

import psycopg

from src.api.services.matches import youtube_thumbnail


def _f(value) -> Optional[float]:
    return float(value) if isinstance(value, Decimal) else value


@dataclass(frozen=True)
class JobRow:
    id: str
    video_id: str
    source_ref: str
    kind: str
    status: str
    model_name: Optional[str]
    hardware: Optional[str]
    db_region: Optional[str]
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    wall_clock_s: Optional[float]
    compute_s: Optional[float]
    # The distribution, together. See the module docstring on why a total alone
    # is not a throughput figure.
    compute_n: Optional[int]
    compute_p50_ms: Optional[float]
    compute_p95_ms: Optional[float]
    compute_max_ms: Optional[float]
    peak_mem_mb: Optional[float]
    peak_mem_source: Optional[str]
    error: Optional[str]


@dataclass(frozen=True)
class KindSummary:
    kind: str
    n_total: int
    n_succeeded: int
    n_failed: int
    n_running: int
    n_queued: int
    wall_clock_s: Optional[float]
    # Null when no job of this kind reported per call timing. Absent rather
    # than zero: a handler that does not report leaves it null, and a zero
    # would read as instantaneous inference.
    median_p50_ms: Optional[float]


@dataclass(frozen=True)
class JobsView:
    jobs: list[JobRow]
    by_kind: list[KindSummary]
    n_total: int
    n_failed: int
    total_wall_clock_s: float
    hardware: list[str]
    regions: list[str]


_COLUMNS = """
    j.id, j.video_id, v.source_ref, j.kind, j.status, j.model_name,
    j.hardware, j.db_region, j.started_at, j.finished_at,
    j.wall_clock_s, j.compute_s, j.compute_n, j.compute_p50_ms,
    j.compute_p95_ms, j.compute_max_ms, j.peak_mem_mb, j.peak_mem_source,
    j.error
"""


def _row(r) -> JobRow:
    return JobRow(
        id=str(r[0]), video_id=str(r[1]), source_ref=r[2], kind=r[3],
        status=r[4], model_name=r[5], hardware=r[6], db_region=r[7],
        started_at=r[8], finished_at=r[9], wall_clock_s=_f(r[10]),
        compute_s=_f(r[11]), compute_n=r[12], compute_p50_ms=_f(r[13]),
        compute_p95_ms=_f(r[14]), compute_max_ms=_f(r[15]),
        peak_mem_mb=_f(r[16]), peak_mem_source=r[17], error=r[18],
    )


def list_jobs(cur: psycopg.Cursor, limit: int = 200,
              status: Optional[str] = None) -> JobsView:
    """The queue, newest first, with per kind totals.

    RLS decides visibility through `owns_video`. This does not filter by owner
    and must not.
    """
    if status:
        cur.execute(
            f"select {_COLUMNS} from jobs j join videos v on v.id = j.video_id "
            "where j.status = %s "
            "order by coalesce(j.started_at, j.finished_at) desc nulls last "
            "limit %s",
            (status, limit),
        )
    else:
        cur.execute(
            f"select {_COLUMNS} from jobs j join videos v on v.id = j.video_id "
            "order by coalesce(j.started_at, j.finished_at) desc nulls last "
            "limit %s",
            (limit,),
        )
    jobs = [_row(r) for r in cur.fetchall()]

    # Summaries come from the whole table rather than from the returned page, so
    # a limit cannot change a total a reader is shown.
    cur.execute(
        """
        select kind,
               count(*),
               count(*) filter (where status = 'succeeded'),
               count(*) filter (where status = 'failed'),
               count(*) filter (where status = 'running'),
               count(*) filter (where status = 'queued'),
               sum(wall_clock_s),
               percentile_cont(0.5) within group (order by compute_p50_ms)
          from jobs
         group by kind
         order by kind
        """
    )
    by_kind = [
        KindSummary(
            kind=r[0], n_total=r[1], n_succeeded=r[2], n_failed=r[3],
            n_running=r[4], n_queued=r[5], wall_clock_s=_f(r[6]),
            median_p50_ms=_f(r[7]),
        )
        for r in cur.fetchall()
    ]

    cur.execute(
        """
        select count(*),
               count(*) filter (where status = 'failed'),
               coalesce(sum(wall_clock_s), 0)
          from jobs
        """
    )
    n_total, n_failed, total_wall = cur.fetchone()

    cur.execute(
        "select distinct hardware from jobs where hardware is not null "
        "order by hardware"
    )
    hardware = [r[0] for r in cur.fetchall()]
    cur.execute(
        "select distinct db_region from jobs where db_region is not null "
        "order by db_region"
    )
    regions = [r[0] for r in cur.fetchall()]

    return JobsView(
        jobs=jobs, by_kind=by_kind, n_total=n_total, n_failed=n_failed,
        total_wall_clock_s=_f(total_wall) or 0.0,
        hardware=hardware, regions=regions,
    )


@dataclass(frozen=True)
class PlayerRow:
    id: str
    full_name: str
    # 'right', 'left' or 'unknown'. This is the column the stroke classifier's
    # `handedness` argument wants: one recorded fact per player beats a per
    # stroke guess from whichever wrist happened to be nearer the ball.
    handedness: Optional[str]
    match_count: int
    # The portrait citation chain from migrations 0008/0009: a source
    # document that names the player, and an image hotlinked from its host at
    # render time. `portrait_thumb_url` is the stored image URL when one
    # exists, else derived from a video source URL; either way the bytes
    # never pass through this system.
    portrait_thumb_url: Optional[str]
    portrait_source_url: Optional[str]
    portrait_source_label: Optional[str]
    # 'left', 'right' or 'full': which part of the image shows them.
    portrait_side: Optional[str]
    # False until the owner has confirmed the face against corpus footage.
    portrait_confirmed: bool
    # Set only at portrait confirmation: the headshot IS this id's photo on
    # WTT's CDN, so confirming the face confirmed the id.
    ittf_id: Optional[str]


def list_players(cur: psycopg.Cursor) -> list[PlayerRow]:
    """Players named by the source videos' own titles.

    Rows exist since 2026-08-15, derived by `scripts/derive_match_titles.py`
    from `videos.source_url`, an owner approved provenance. The count joins
    through `match_players`, which `scripts/link_players.py` fills from the
    same titles. `matches.player_near` and `player_far` stay null: a title
    says who played, not which end they stood at, and a title order mapped
    onto table ends would be an invented fact wearing a real column.
    """
    cur.execute(
        """
        select p.id, p.full_name, p.handedness,
               (select count(*) from match_players mp
                 where mp.player_id = p.id),
               p.portrait_source_url, p.portrait_source_label,
               p.portrait_side, p.portrait_confirmed_at, p.portrait_image_url,
               p.ittf_id
          from players p
         order by p.full_name
        """
    )
    return [
        PlayerRow(
            id=str(r[0]), full_name=r[1], handedness=r[2], match_count=r[3],
            portrait_thumb_url=r[8] or youtube_thumbnail(r[4]),
            portrait_source_url=r[4], portrait_source_label=r[5],
            portrait_side=r[6], portrait_confirmed=r[7] is not None,
            ittf_id=r[9],
        )
        for r in cur.fetchall()
    ]


@dataclass(frozen=True)
class PlayerDetail:
    player: PlayerRow
    # The matches whose source titles name this player, as full summaries so
    # the detail page renders the same cards the matches index does.
    matches: list


def player_detail(cur: psycopg.Cursor, player_id: str) -> Optional[PlayerDetail]:
    """One player and their matches, or None. RLS decides visibility, so
    'not yours' and 'no such' are one answer, like the matches route.

    The player is found in Python rather than by binding the raw path
    segment into SQL, so a malformed id is a miss rather than a cast error.
    """
    player = next((p for p in list_players(cur) if p.id == player_id), None)
    if player is None:
        return None
    cur.execute(
        "select match_id from match_players where player_id = %s",
        (player.id,),
    )
    match_ids = {str(r[0]) for r in cur.fetchall()}
    from src.api.services.matches import list_matches
    matches = [m for m in list_matches(cur) if m.id in match_ids]
    return PlayerDetail(player=player, matches=matches)
