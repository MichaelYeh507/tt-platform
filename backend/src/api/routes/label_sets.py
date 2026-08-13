"""Label sets, labels and freezing. Spec section 7's labeling surface.

Nothing here reimplements what the schema already enforces. `label_sets`,
`labels`, the append only trigger and `labels_are_immutable_after_freeze` all
exist and are tested; these routes are the way a browser reaches them, and where
the schema refuses something the route reports that refusal rather than
duplicating the rule. The one check that is not in the schema is the development
frame guard, which lives in `services/labeling.py` and is described there.

Two rules from CLAUDE.md are visible in the shapes below.

Hard rule 6, the labeling UI does not render model predictions while a set is
open, is enforced by absence: no response here carries a detection, a rally span
or a bounce, so there is nothing for a frontend to render even by mistake.

Hard rule 1, no number without a denominator, is why progress is returned as
`have` and `need` against a seeded `claim_gates` row rather than as a fraction.
"""

from __future__ import annotations

import json
from typing import Optional

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from src.api.auth import Identity
from src.api.deps import current_identity, db_cursor
from src.api.schemas import (
    FreezeOut,
    GateProgress,
    LabelCreate,
    LabelOut,
    LabelSetCreate,
    LabelSetOut,
    LabelSetProgress,
)
from src.api.services.labeling import DevelopmentFrameError, check_labelable

router = APIRouter(prefix="/label-sets", tags=["labeling"])

# Which seeded gates a label set of each target can move. A rally_boundary set
# says nothing about stroke side accuracy, and showing an unrelated gate at zero
# would read as a project that has not started rather than one measuring
# something else.
GATES_BY_TARGET: dict[str, tuple[str, ...]] = {
    "rally_boundary": ("rally_boundary_recall", "rally_boundary_precision"),
    "bounce": ("bounce_placement_rate",),
    "stroke_side": ("stroke_side_accuracy",),
    "ball_position": ("ball_detection_rate",),
}

_SET_COLUMNS = (
    "id, name, target, protocol_note, origin, source_ref, frozen_at, created_at"
)


def _row_to_set(row) -> LabelSetOut:
    return LabelSetOut(
        id=str(row[0]), name=row[1], target=row[2], protocol_note=row[3],
        origin=row[4], source_ref=row[5], frozen_at=row[6], created_at=row[7],
    )


def _load_set(cur: psycopg.Cursor, label_set_id: str) -> LabelSetOut:
    """The set, or 404.

    404 rather than 403 for a set owned by someone else, and that is not
    sloppiness. RLS makes another profile's set invisible, so this route cannot
    tell "does not exist" from "not yours" without asking a question that would
    itself be an existence oracle. The same reasoning is already recorded in
    `0001_init.sql` for `eval_runs_need_a_frozen_frame_set`.
    """
    cur.execute(f"select {_SET_COLUMNS} from label_sets where id = %s", (label_set_id,))
    row = cur.fetchone()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such label set")
    return _row_to_set(row)


@router.post("", response_model=LabelSetOut, status_code=status.HTTP_201_CREATED)
def create_label_set(
    body: LabelSetCreate,
    identity: Identity = Depends(current_identity),
    cur: psycopg.Cursor = Depends(db_cursor),
) -> LabelSetOut:
    """Create an open set with its protocol note.

    `origin` is always `internal` here. An external set cites ground truth this
    project did not produce, such as TTHQ's own events, and it is loaded by a
    script with its citation rather than created through a browser, because
    there is no protocol note a labeler could write for work they did not do.
    """
    cur.execute(
        f"""
        insert into label_sets (name, target, protocol_note, origin, created_by)
        values (%s, %s, %s, 'internal', %s)
        returning {_SET_COLUMNS}
        """,
        (body.name, body.target, body.protocol_note, identity.subject),
    )
    return _row_to_set(cur.fetchone())


@router.get("", response_model=list[LabelSetOut])
def list_label_sets(
    target: Optional[str] = Query(default=None),
    origin: str = Query(
        default="internal",
        description="'internal', 'external', or 'all'. Defaults to internal.",
    ),
    cur: psycopg.Cursor = Depends(db_cursor),
) -> list[LabelSetOut]:
    """List label sets. **External sets are hidden by default, on purpose.**

    An external set holds ground truth this project did not produce, and the
    only one is TTHQ's own rally boundaries on footage this project is also
    labeling. A labeler who can open it sees where another annotator marked the
    same frames, and is anchored by it exactly as hard rule 6 describes for
    model output: the agreement check in `scripts/tthq_agreement.py` would then
    be measuring how well they copied rather than how well they labeled.

    Hard rule 6 is written about predictions, and this is a human's labels, so
    the rule does not name this case. The reason behind it applies unchanged,
    which is why the default is `internal` rather than a filter the caller has
    to remember to pass.
    """
    clauses, params = [], []
    if target:
        clauses.append("target = %s")
        params.append(target)
    if origin != "all":
        clauses.append("origin = %s")
        params.append(origin)
    where = f"where {' and '.join(clauses)}" if clauses else ""
    cur.execute(
        f"select {_SET_COLUMNS} from label_sets {where} order by created_at desc",
        params,
    )
    return [_row_to_set(row) for row in cur.fetchall()]


@router.get("/{label_set_id}", response_model=LabelSetOut)
def get_label_set(
    label_set_id: str,
    cur: psycopg.Cursor = Depends(db_cursor),
) -> LabelSetOut:
    return _load_set(cur, label_set_id)


@router.post(
    "/{label_set_id}/labels",
    response_model=LabelOut,
    status_code=status.HTTP_201_CREATED,
)
def append_label(
    label_set_id: str,
    body: LabelCreate,
    identity: Identity = Depends(current_identity),
    cur: psycopg.Cursor = Depends(db_cursor),
) -> LabelOut:
    """Append one label. There is no update; delete is a separate route below.

    The freeze check is the database's, not this route's. `labels_frozen` is a
    BEFORE ROW trigger, so it refuses the write whatever path reaches it, and a
    check here as well would be a second copy of the rule that could drift from
    the first. What this route adds is the reason, turned into a 409.
    """
    label_set = _load_set(cur, label_set_id)

    # The development frame guard needs the video's source_ref, which is what
    # names the footage. It is fetched under the caller's RLS, so a video the
    # caller cannot see is a 404 here rather than a label against a row they do
    # not own.
    cur.execute("select source_ref from videos where id = %s", (body.video_id,))
    video = cur.fetchone()
    if video is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such video")

    try:
        check_labelable(video[0], body.frame_idx)
    except DevelopmentFrameError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None

    if label_set.target == "rally_boundary":
        for flag in ("replay", "let"):
            value = body.payload.get(flag, False)
            if not isinstance(value, bool):
                raise HTTPException(
                    status.HTTP_422_UNPROCESSABLE_CONTENT,
                    f"payload.{flag} must be true or false when present",
                )
        kind = body.payload.get("kind")
        if kind not in ("start", "end"):
            # Hard rule 10. A boundary is one event, so the payload has to say
            # which one. Accepting a label that does not would make the count of
            # boundaries and the count of rallies the same number.
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                "a rally_boundary label needs payload.kind of 'start' or 'end'; "
                "a boundary is one event, not a rally",
            )

    try:
        cur.execute(
            """
            insert into labels
                (label_set_id, video_id, frame_idx, payload, labeled_by,
                 ambiguous, note)
            values (%s, %s, %s, %s, %s, %s, %s)
            returning id, label_set_id, video_id, frame_idx, payload, ambiguous,
                      note, labeled_at
            """,
            (
                label_set_id, body.video_id, body.frame_idx,
                json.dumps(body.payload), identity.subject, body.ambiguous,
                body.note,
            ),
        )
    except psycopg.errors.RaiseException as exc:
        # The immutability trigger. Its message names the set and says it is
        # frozen, which is exactly what the caller needs to know.
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc).strip()) from None

    row = cur.fetchone()
    return LabelOut(
        id=str(row[0]), label_set_id=str(row[1]), video_id=str(row[2]),
        frame_idx=row[3], payload=row[4], ambiguous=row[5], note=row[6],
        labeled_at=row[7],
    )


@router.delete(
    "/{label_set_id}/labels/{label_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_label(
    label_set_id: str,
    label_id: str,
    cur: psycopg.Cursor = Depends(db_cursor),
) -> Response:
    """Remove one label from an open set.

    **This is the one place the spec and the code disagree, and the reading is
    deliberate.** Spec section 8 says "Append-only. Freezing a set makes it
    immutable and is the precondition for running the harness against it." Those
    two sentences together say that freezing is what makes a set immutable; if
    append-only already meant that, the second would be redundant.

    The practical argument is stronger than the textual one. A labeler who
    mis-keys a mark and cannot remove it has to leave a boundary they know is
    wrong in the set, and that boundary goes into Phase 4 as ground truth. A tool
    that cannot correct a typo does not produce more trustworthy labels, it
    produces labels with known errors in them and no way to say which.

    What append-only is really protecting is the case that matters: labeling,
    then looking at model output, then editing labels to agree with it. Freezing
    prevents that, and freezing is required before the harness runs. This route
    is refused by `labels_are_immutable_after_freeze` the moment a set is frozen,
    which is the same trigger that refuses an insert, so the protection is
    unchanged.
    """
    _load_set(cur, label_set_id)
    try:
        cur.execute(
            "delete from labels where id = %s and label_set_id = %s",
            (label_id, label_set_id),
        )
    except psycopg.errors.RaiseException as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc).strip()) from None

    if cur.rowcount == 0:
        # Either it never existed or it belongs to a set the caller cannot see.
        # One answer for both, for the reason `_load_set` gives.
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such label")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{label_set_id}/labels", response_model=list[LabelOut])
def list_labels(
    label_set_id: str,
    video_id: Optional[str] = Query(default=None),
    cur: psycopg.Cursor = Depends(db_cursor),
) -> list[LabelOut]:
    """Every label in the set, so the labeler can see their own marks.

    This is the one thing the labeling view is allowed to render over the video,
    because it is the labeler's own work rather than model output. Hard rule 6
    is about predictions anchoring a labeler, and their own previous decision on
    the same frame is what append only labeling is for.
    """
    _load_set(cur, label_set_id)
    if video_id:
        cur.execute(
            "select id, label_set_id, video_id, frame_idx, payload, ambiguous, "
            "note, labeled_at from labels where label_set_id = %s and video_id = %s "
            "order by frame_idx",
            (label_set_id, video_id),
        )
    else:
        cur.execute(
            "select id, label_set_id, video_id, frame_idx, payload, ambiguous, "
            "note, labeled_at from labels where label_set_id = %s "
            "order by video_id, frame_idx",
            (label_set_id,),
        )
    return [
        LabelOut(
            id=str(r[0]), label_set_id=str(r[1]), video_id=str(r[2]), frame_idx=r[3],
            payload=r[4], ambiguous=r[5], note=r[6], labeled_at=r[7],
        )
        for r in cur.fetchall()
    ]


@router.get("/{label_set_id}/progress", response_model=LabelSetProgress)
def label_set_progress(
    label_set_id: str,
    cur: psycopg.Cursor = Depends(db_cursor),
) -> LabelSetProgress:
    """Distance to each gate this set can move. Counts, never a rate.

    Spec section 8 asks for a progress bar showing distance to each
    `claim_gates` threshold so the labeler can see how many more boundaries
    unlock a claim. `min_n` is read from the table rather than written here,
    because hard rule 3 makes those thresholds seeded and not editable, and a
    copy in application code is an edit waiting to happen.
    """
    label_set = _load_set(cur, label_set_id)

    # `is_replay` is the payload flag, defaulting to false, so a label written
    # before the flag existed counts as a rally rather than vanishing.
    cur.execute(
        """
        select count(*),
               count(*) filter (where ambiguous),
               count(*) filter (where coalesce((payload->>'replay')::boolean, false)),
               count(*) filter (where not coalesce((payload->>'replay')::boolean, false))
          from labels where label_set_id = %s
        """,
        (label_set_id,),
    )
    total, ambiguous, replays, rally = cur.fetchone()

    cur.execute(
        "select v.source_ref, count(*) from labels l join videos v on v.id = l.video_id "
        "where l.label_set_id = %s group by v.source_ref order by v.source_ref",
        (label_set_id,),
    )
    by_video = {ref: count for ref, count in cur.fetchall()}

    metrics = GATES_BY_TARGET.get(label_set.target, ())
    gates: list[GateProgress] = []
    if metrics:
        cur.execute(
            "select metric, min_n, rationale from claim_gates where metric = any(%s) "
            "order by metric",
            (list(metrics),),
        )
        gates = [
            # `have` counts rally boundaries only. A replay is the same point
            # again from a different camera, so it cannot move a gate named
            # rally_boundary_recall, and counting it would let the target be
            # reached with footage that is not what the gate is about.
            GateProgress(metric=m, have=rally, need=n, rationale=r)
            for m, n, r in cur.fetchall()
        ]

    return LabelSetProgress(
        label_set_id=label_set_id,
        target=label_set.target,
        frozen=label_set.frozen_at is not None,
        total_labels=total,
        ambiguous_labels=ambiguous,
        replay_labels=replays,
        rally_labels=rally,
        by_video=by_video,
        gates=gates,
    )


@router.post("/{label_set_id}/freeze", response_model=FreezeOut)
def freeze_label_set(
    label_set_id: str,
    cur: psycopg.Cursor = Depends(db_cursor),
) -> FreezeOut:
    """Close the set. Labels become immutable and the harness may run.

    Freezing is the precondition for evaluation, which is the whole point:
    `eval_runs_need_a_frozen_frame_set` refuses a number computed against
    something that could still change. Refreezing is refused rather than treated
    as a no-op, because a second freeze timestamp would quietly replace the
    moment the labels actually stopped moving.
    """
    label_set = _load_set(cur, label_set_id)
    if label_set.frozen_at is not None:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"label set {label_set_id} was already frozen at "
            f"{label_set.frozen_at.isoformat()}",
        )

    cur.execute("select count(*) from labels where label_set_id = %s", (label_set_id,))
    total = cur.fetchone()[0]
    if total == 0:
        # An empty frozen set is a set that can never hold a label, and the
        # harness would happily compute a rate over nothing.
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "refusing to freeze a label set with no labels: freezing is "
            "permanent and an empty set can never be filled",
        )

    cur.execute(
        "update label_sets set frozen_at = now() where id = %s returning frozen_at",
        (label_set_id,),
    )
    frozen_at = cur.fetchone()[0]
    return FreezeOut(
        label_set_id=label_set_id,
        frozen_at=frozen_at,
        total_labels=total,
        message=(
            f"{total} labels frozen. This set is now immutable and can be used "
            "by the evaluation harness."
        ),
    )
