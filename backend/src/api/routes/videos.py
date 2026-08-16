"""Videos the labeler can open, and the media itself.

Serving the bytes from this API rather than from a static host is deliberate.
The media is not in the repository and must never be, so there is no build step
that could publish it, and the only process that knows where `TTHQ_VIDEO_DIR`
points is this one. It also means a request for footage passes the same identity
check as a request for a label.

Range requests are implemented because `<video>` needs them. A browser seeks by
asking for a byte range, and a server that answers every request with the whole
file makes seeking cost the length of the video. That is the difference between
J/L stepping feeling instant and feeling broken, and the labeling throughput
target is a measurement this has to not spoil.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator, Optional

import psycopg
from fastapi import (
    APIRouter,
    Depends,
    Header,
    HTTPException,
    Query,
    Response,
    status,
)
from fastapi.responses import StreamingResponse

from src.api.auth import Identity
from src.api.deps import current_identity, db_cursor
from src.api.schemas import BallTrackOut, MediaTicketOut, PoseTrackOut, VideoOut
from src.api.services import ball_track as ball_track_service
from src.api.services import pose_track as pose_track_service
from src.api.services import media_tickets
from src.api.services.labeling import label_window

router = APIRouter(prefix="/videos", tags=["labeling"])

# Read in 512 KiB pieces. Large enough that a seek is a handful of reads, small
# enough that a cancelled request stops promptly rather than pushing megabytes
# nobody is listening for.
CHUNK = 512 * 1024

_RANGE_HEADER = re.compile(r"^bytes=(\d*)-(\d*)$")

_VIDEO_COLUMNS = (
    "id, source_ref, manifest_key, fps, width, height, frame_count, in_tthq_split"
)


def _row_to_video(row) -> VideoOut:
    window = label_window(row[1])
    return VideoOut(
        id=str(row[0]), source_ref=row[1], manifest_key=row[2],
        fps=float(row[3]) if row[3] is not None else None,
        width=row[4], height=row[5], frame_count=row[6], in_tthq_split=row[7],
        first_labelable_frame=window.first_labelable_frame,
        development_reason=window.reason,
    )


@router.get("", response_model=list[VideoOut])
def list_videos(cur: psycopg.Cursor = Depends(db_cursor)) -> list[VideoOut]:
    cur.execute(f"select {_VIDEO_COLUMNS} from videos order by source_ref")
    return [_row_to_video(row) for row in cur.fetchall()]


@router.get("/{video_id}", response_model=VideoOut)
def get_video(
    video_id: str, cur: psycopg.Cursor = Depends(db_cursor)
) -> VideoOut:
    cur.execute(f"select {_VIDEO_COLUMNS} from videos where id = %s", (video_id,))
    row = cur.fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such video")
    return _row_to_video(row)


@router.get("/{video_id}/ball-track", response_model=BallTrackOut)
def get_ball_track(
    video_id: str,
    from_frame: int = Query(0, ge=0, description="inclusive"),
    to_frame: int = Query(..., ge=0, description="inclusive"),
    cur: psycopg.Cursor = Depends(db_cursor),
) -> BallTrackOut:
    """Per frame ball positions and bounce marks over one window of footage.

    This is what draws the overlay on the video, which spec section 9 asked for
    and Phase 5 did not build.

    **A frame with no detection is absent from `points` and stays absent.** The
    caller must draw nothing there. Interpolating across the gap would put an
    invented ball on real footage, where a viewer has no way to tell it from an
    observed one, and the smooth arc it produces is exactly what makes it
    convincing.

    The window is capped at `MAX_SPAN_FRAMES`. Ask for a wider one and this
    answers 422 rather than truncating, because a silently shortened window
    renders as the ball disappearing partway through.
    """
    try:
        track = ball_track_service.ball_track(cur, video_id, from_frame, to_frame)
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)
        ) from exc
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such video")
    return BallTrackOut.model_validate(track)


@router.get("/{video_id}/pose-track", response_model=PoseTrackOut)
def get_pose_track(
    video_id: str,
    from_frame: int = Query(0, ge=0, description="inclusive"),
    to_frame: int = Query(..., ge=0, description="inclusive"),
    cur: psycopg.Cursor = Depends(db_cursor),
) -> PoseTrackOut:
    """Per frame player poses over one window of footage, for the skeleton
    overlay. Same contract as the ball track: a frame with no pose is absent
    and stays absent, the window is capped and a wider request answers 422
    rather than truncating, and the counts in the payload are never divided.
    Joint heatmap scores travel untransformed and are not probabilities."""
    try:
        track = pose_track_service.pose_track(cur, video_id, from_frame, to_frame)
    except ValueError as exc:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)
        ) from exc
    if track is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such video")
    return PoseTrackOut.model_validate(track)


def _source_ref_for_ticketed_video(video_id: str) -> Optional[str]:
    """The source_ref for a video whose ticket has already been checked.

    Runs as the service role rather than as the caller, because the media route
    has no identity to become: the ticket is the credential. That is safe only
    because the ticket was issued through a lookup that did run under the
    caller's RLS, and it is the reason the two steps are separate routes.
    """
    from src.api import db as api_db

    with api_db.as_service() as cur:
        cur.execute("select source_ref from videos where id = %s", (video_id,))
        row = cur.fetchone()
        return row[0] if row else None


def _media_path(source_ref: str) -> Path:
    """Where this video's bytes are, or 404.

    Resolution goes through the labeling copy first. `media.py` writes a short
    keyframe interval re-encode beside the original, and that is the file the
    labeler must be served: seeking the original costs a decode from a keyframe
    that can be seconds away.
    """
    from src.api.services.media import resolve_labeling_media

    path = resolve_labeling_media(source_ref)
    if path is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            f"no media on disk for {source_ref}. Run fetch.py, then "
            "scripts/prepare_labeling_media.py.",
        )
    return path


def _parse_range(header: str, size: int) -> Optional[tuple[int, int]]:
    """An inclusive byte range, or None when the header is not one we serve.

    Returning None rather than raising for a multi range or an unreadable header
    lets the caller answer with the whole file, which is what the spec asks for
    and what every browser copes with.
    """
    match = _RANGE_HEADER.match(header.strip())
    if not match:
        return None
    start_text, end_text = match.groups()
    if not start_text and not end_text:
        return None
    if not start_text:
        # `bytes=-500` is the last 500 bytes.
        length = int(end_text)
        if length <= 0:
            return None
        return max(0, size - length), size - 1
    start = int(start_text)
    end = int(end_text) if end_text else size - 1
    if start >= size:
        return None
    return start, min(end, size - 1)


def _stream(path: Path, start: int, end: int) -> Iterator[bytes]:
    remaining = end - start + 1
    with path.open("rb") as handle:
        handle.seek(start)
        while remaining > 0:
            chunk = handle.read(min(CHUNK, remaining))
            if not chunk:
                break
            remaining -= len(chunk)
            yield chunk


@router.post("/{video_id}/media-ticket", response_model=MediaTicketOut)
def create_media_ticket(
    video_id: str,
    identity: Identity = Depends(current_identity),
    cur: psycopg.Cursor = Depends(db_cursor),
) -> MediaTicketOut:
    """A short lived ticket a `<video>` element can use.

    This is the authenticated step. The lookup runs under the caller's RLS, so a
    ticket is only ever issued for a video the caller can already see, and the
    media route below does no ownership check of its own because this one has
    already made it.
    """
    cur.execute("select id from videos where id = %s", (video_id,))
    if cur.fetchone() is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such video")

    token = media_tickets.store().issue(video_id, identity.subject)
    return MediaTicketOut(
        video_id=video_id,
        url=f"/videos/{video_id}/media?ticket={token}",
        expires_in_s=int(media_tickets.TICKET_LIFETIME_S),
    )


@router.get("/{video_id}/media")
def get_media(
    video_id: str,
    ticket: str = Query(..., description="from POST /videos/{id}/media-ticket"),
    range_header: Optional[str] = Header(default=None, alias="Range"),
) -> Response:
    """The bytes. Authenticated by ticket rather than by bearer token.

    Deliberately no database dependency. The ticket already encodes the fact
    that an authenticated caller who could see this video asked for it, so
    re-checking would open a pooled connection and run RLS for every range
    request a seeking video makes, which is many per second.
    """
    resolved = media_tickets.store().resolve(ticket, video_id)
    if resolved is None:
        # One status for expired, unknown, and issued-for-another-video. Which
        # of the three it was is not information a caller needs and telling
        # them turns the route into an oracle for which videos exist.
        raise HTTPException(status.HTTP_403_FORBIDDEN, "media ticket is not valid")

    source_ref = _source_ref_for_ticketed_video(video_id)
    if source_ref is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such video")

    path = _media_path(source_ref)
    size = path.stat().st_size
    common = {
        "accept-ranges": "bytes",
        # The bytes never change once written, and a labeling session seeks the
        # same file constantly.
        "cache-control": "private, max-age=3600",
    }

    if range_header:
        parsed = _parse_range(range_header, size)
        if parsed is None and _RANGE_HEADER.match(range_header.strip()):
            # A syntactically valid range that falls outside the file. The spec
            # requires 416 with the real size so the client can correct itself.
            return Response(
                status_code=status.HTTP_416_RANGE_NOT_SATISFIABLE,
                headers={"content-range": f"bytes */{size}", **common},
            )
        if parsed is not None:
            start, end = parsed
            return StreamingResponse(
                _stream(path, start, end),
                status_code=status.HTTP_206_PARTIAL_CONTENT,
                media_type="video/mp4",
                headers={
                    "content-range": f"bytes {start}-{end}/{size}",
                    "content-length": str(end - start + 1),
                    **common,
                },
            )

    return StreamingResponse(
        _stream(path, 0, size - 1),
        media_type="video/mp4",
        headers={"content-length": str(size), **common},
    )
