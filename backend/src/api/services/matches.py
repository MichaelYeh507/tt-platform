"""Matches, and what the pipeline produced inside them.

A match is one broadcast. Its videos are the cuts taken from it, each with its
own frame 0, so nothing here adds frame indices across videos: a rally at frame
900 of `10@300-900` and a rally at frame 900 of `10` are different instants and
summing them would be a category error. Counts aggregate, frames do not.

**Rally durations are reported as segmented, not as a coach would describe
them.** The labeled start is the racket contact and the labeled end is the last
contact, which sit about 0.36 s after and 0.30 s before the instants the rules
call in play and dead. Both constants were measured and recorded before Phase 4
ran, so adding them back in a display layer is legitimate and uncontaminated.
This module does not add them, because it reports what the segmenter produced and
that is the quantity `rally_boundary_recall` is denominated against. A display
that wants rules correct durations applies the offsets on top and says it did.
"""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Optional

import psycopg


def _as_float(value) -> Optional[float]:
    return float(value) if isinstance(value, Decimal) else value


# A YouTube video id, and nothing looser: an URL that does not yield exactly
# this shape yields no thumbnail rather than a guessed one.
_YOUTUBE_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")


def youtube_thumbnail(source_url: Optional[str]) -> Optional[str]:
    """The video's own thumbnail on YouTube's CDN, or None.

    Computed, never stored: `videos.source_url` is provenance the fetch
    recorded, and the thumbnail is the same document's card image. The bytes
    are served by YouTube to the viewer's browser; nothing is fetched server
    side and nothing lands in this repository, which is what hard rule 4
    requires of corpus media.
    """
    if not source_url:
        return None
    try:
        parsed = urllib.parse.urlparse(source_url)
    except ValueError:
        return None
    host = (parsed.hostname or "").lower()
    video_id: Optional[str] = None
    if host == "youtu.be":
        video_id = parsed.path.lstrip("/").split("/")[0]
    elif host == "www.youtube.com" or host == "youtube.com" \
            or host == "m.youtube.com":
        query = urllib.parse.parse_qs(parsed.query)
        if "v" in query:
            video_id = query["v"][0]
        elif parsed.path.startswith(("/embed/", "/shorts/", "/live/")):
            segments = [s for s in parsed.path.split("/") if s]
            video_id = segments[1] if len(segments) > 1 else None
    if video_id and _YOUTUBE_ID.match(video_id):
        return f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    return None


@dataclass(frozen=True)
class PlayerInMatch:
    """A player the match's source title names, enough for an identity
    header: who, which side of the ' vs ', and the cited portrait."""

    id: str
    full_name: str
    # 1 or 2: the side of the ' vs ' in the source title. A draw side from
    # the title, never a camera end.
    title_side: int
    portrait_thumb_url: Optional[str]


@dataclass(frozen=True)
class MatchSummary:
    id: str
    title: str
    event_name: Optional[str]
    played_on: Optional[date]
    created_at: datetime
    video_count: int
    rally_count: int
    bounce_count: int
    trajectory_count: int
    # Summed across the match's videos. Frames are not comparable across cuts
    # but a count of them is a size, which is.
    frame_count: Optional[int]
    # The source video's own thumbnail, hotlinked from its host. None when no
    # source_url yields one; the card renders without an image rather than
    # standing something in for it.
    thumbnail_url: Optional[str]
    # The players the source title names, via match_players. Empty when the
    # title named nobody; nothing stands in for them.
    players: list[PlayerInMatch]


@dataclass(frozen=True)
class VideoInMatch:
    id: str
    source_ref: str
    manifest_key: Optional[str]
    fps: Optional[float]
    frame_count: Optional[int]
    duration_s: Optional[float]
    in_tthq_split: Optional[str]
    rally_count: int
    # True when this row is a --range cut rather than the head of the source.
    # Its frame 0 is not the source's frame 0, which anything mapping a frame
    # index to an instant has to know.
    is_range_cut: bool


@dataclass(frozen=True)
class Rally:
    id: str
    video_id: str
    source_ref: str
    start_frame: int
    end_frame: int
    shot_count: Optional[int]
    source: str
    fps: Optional[float]
    bounce_count: int
    has_trajectory: bool

    @property
    def frame_span(self) -> int:
        return self.end_frame - self.start_frame

    @property
    def duration_s(self) -> Optional[float]:
        """As segmented. See the module docstring on what this is not."""
        if not self.fps:
            return None
        return self.frame_span / self.fps


def list_matches(cur: psycopg.Cursor) -> list[MatchSummary]:
    """Every match the caller can see, with what the pipeline produced in it.

    RLS decides visibility. This does not filter by owner and must not: two
    places deciding the same thing is how they come to disagree.
    """
    cur.execute(
        """
        select m.id, m.title, m.event_name, m.played_on, m.created_at,
               (select count(*) from videos v where v.match_id = m.id),
               (select count(*) from rallies r
                  join videos v on v.id = r.video_id where v.match_id = m.id),
               (select count(*) from bounces b
                  join rallies r on r.id = b.rally_id
                  join videos v on v.id = r.video_id where v.match_id = m.id),
               (select count(*) from trajectories t
                  join rallies r on r.id = t.rally_id
                  join videos v on v.id = r.video_id where v.match_id = m.id),
               (select sum(v.frame_count) from videos v where v.match_id = m.id),
               (select min(v.source_url) from videos v
                 where v.match_id = m.id and v.source_url is not null)
          from matches m
         order by m.title
        """
    )
    rows = cur.fetchall()

    # One pass for every match's named players, grouped in Python: four
    # matches and at most four names each, so a join beats a query per row.
    cur.execute(
        """
        select mp.match_id, p.id, p.full_name, mp.title_side,
               p.portrait_image_url, p.portrait_source_url
          from match_players mp
          join players p on p.id = mp.player_id
         order by mp.match_id, mp.title_side, p.full_name
        """
    )
    players_by_match: dict[str, list[PlayerInMatch]] = {}
    for match_id, player_id, name, side, image_url, source_url in cur.fetchall():
        players_by_match.setdefault(str(match_id), []).append(
            PlayerInMatch(
                id=str(player_id), full_name=name, title_side=side,
                portrait_thumb_url=image_url or youtube_thumbnail(source_url),
            )
        )

    return [
        MatchSummary(
            id=str(row[0]), title=row[1], event_name=row[2], played_on=row[3],
            created_at=row[4], video_count=row[5], rally_count=row[6],
            bounce_count=row[7], trajectory_count=row[8], frame_count=row[9],
            thumbnail_url=youtube_thumbnail(row[10]),
            players=players_by_match.get(str(row[0]), []),
        )
        for row in rows
    ]


def get_match(cur: psycopg.Cursor, match_id: str) -> Optional[MatchSummary]:
    for match in list_matches(cur):
        if match.id == match_id:
            return match
    return None


def videos_in(cur: psycopg.Cursor, match_id: str) -> list[VideoInMatch]:
    cur.execute(
        """
        select v.id, v.source_ref, v.manifest_key, v.fps, v.frame_count,
               v.duration_s, v.in_tthq_split,
               (select count(*) from rallies r where r.video_id = v.id)
          from videos v
         where v.match_id = %s
         order by v.source_ref
        """,
        (match_id,),
    )
    return [
        VideoInMatch(
            id=str(row[0]), source_ref=row[1], manifest_key=row[2],
            fps=_as_float(row[3]), frame_count=row[4],
            duration_s=_as_float(row[5]), in_tthq_split=row[6],
            rally_count=row[7],
            # `10@300-900` is a cut; `10` is the head of the source.
            is_range_cut="@" in row[1],
        )
        for row in cur.fetchall()
    ]


def rallies_in(cur: psycopg.Cursor, match_id: str) -> list[Rally]:
    """Every rally in the match, ordered by video then by start frame.

    Not ordered by frame alone. Two cuts of one broadcast both start at frame 0,
    so a global frame ordering would interleave them into a sequence that never
    happened.
    """
    cur.execute(
        """
        select r.id, r.video_id, v.source_ref, r.start_frame, r.end_frame,
               r.shot_count, r.source, v.fps,
               (select count(*) from bounces b where b.rally_id = r.id),
               exists (select 1 from trajectories t where t.rally_id = r.id)
          from rallies r
          join videos v on v.id = r.video_id
         where v.match_id = %s
         order by v.source_ref, r.start_frame
        """,
        (match_id,),
    )
    return [
        Rally(
            id=str(row[0]), video_id=str(row[1]), source_ref=row[2],
            start_frame=row[3], end_frame=row[4], shot_count=row[5],
            source=row[6], fps=_as_float(row[7]), bounce_count=row[8],
            has_trajectory=row[9],
        )
        for row in cur.fetchall()
    ]
