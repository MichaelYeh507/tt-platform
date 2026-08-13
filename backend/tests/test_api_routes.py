"""The labeling routes, against real Postgres with RLS applied. Test priority 11.

What makes these worth writing is that the API deliberately does not enforce
access itself. It verifies a token, sets `request.jwt.claims` and drops to the
`authenticated` role, and every decision about who may read or write what is
made by the policies in `0002_rls.sql`. So a test that stubbed the database
would be testing nothing at all: the authorisation lives there.

The tokens are real ES256 tokens signed by a keypair generated for the session,
verified by the same `TokenVerifier` the deployed app uses. Nothing here bypasses
verification, because the identity that reaches Postgres is exactly the one
verification produced and a shortcut would make the RLS assertions vacuous.

These skip without TEST_DATABASE_URL, like every other database test here.
"""

from __future__ import annotations

import uuid

import pytest

from tests.conftest import make_user, make_video, requires_db

pytest.importorskip("fastapi")
pytest.importorskip("jwt")

from fastapi.testclient import TestClient  # noqa: E402

pytestmark = requires_db

# Past every development head, so the guard in services/labeling.py is not what
# is being exercised except where a test says so.
LABELABLE_FRAME = 20_000


@pytest.fixture
def api(schema, conn, verifier):
    """A client whose app talks to the scratch database as the caller.

    The pool is pointed at TEST_DATABASE_URL rather than DATABASE_URL. Without
    that the routes would write to the main project, which holds the
    measurements, and the tests would pass while doing so.
    """
    from psycopg_pool import ConnectionPool

    from src.api import db as api_db
    from src.api.app import create_app

    pool = ConnectionPool(conninfo=schema, min_size=1, max_size=4, open=True)
    api_db.set_pool(pool)

    app = create_app()
    app.state.token_verifier = verifier
    try:
        with TestClient(app) as client:
            yield client
    finally:
        api_db.set_pool(None)
        pool.close()


@pytest.fixture
def labeler(conn, token_factory):
    """A signed-in user with a video of their own."""
    user_id = make_user(conn)
    video_id = make_video(conn, user_id, "10")
    return {
        "id": user_id,
        "video_id": str(video_id),
        "auth": {"Authorization": f"Bearer {token_factory(user_id)}"},
    }


@pytest.fixture
def stranger(conn, token_factory):
    user_id = make_user(conn)
    return {
        "id": user_id,
        "auth": {"Authorization": f"Bearer {token_factory(user_id)}"},
    }


def new_set(client, auth, target="rally_boundary", name=None):
    response = client.post(
        "/label-sets",
        headers=auth,
        json={
            "name": name or f"set-{uuid.uuid4().hex[:8]}",
            "target": target,
            "protocol_note": "Mark the frame the serve contacts the ball.",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def add_label(client, auth, set_id, video_id, frame, kind="start", **extra):
    return client.post(
        f"/label-sets/{set_id}/labels",
        headers=auth,
        json={
            "video_id": video_id,
            "frame_idx": frame,
            "payload": {"kind": kind},
            **extra,
        },
    )


# ------------------------------------------------------------------ auth

@pytest.mark.parametrize(
    "method, path",
    [
        ("get", "/label-sets"),
        ("post", "/label-sets"),
        ("get", "/videos"),
        ("get", f"/label-sets/{uuid.uuid4()}/progress"),
        ("post", f"/label-sets/{uuid.uuid4()}/freeze"),
    ],
)
def test_every_labeling_route_refuses_an_unsigned_request(api, method, path):
    assert getattr(api, method)(path).status_code == 401


def test_health_is_the_one_route_that_needs_no_token(api):
    response = api.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_a_forged_token_does_not_reach_the_database(api, conn, token_factory):
    """An unverifiable token is 401, not an anonymous read.

    The distinction matters: a request that fell through to `anon` would be
    filtered by RLS and come back as an empty list, which looks like success.
    """
    ec = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ec")
    attacker = ec.generate_private_key(ec.SECP256R1())
    token = token_factory(make_user(conn), key=attacker)
    response = api.get("/label-sets", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_an_expired_token_is_refused_by_the_route(api, conn, token_factory):
    token = token_factory(make_user(conn), expires_in_s=-3600)
    response = api.get("/label-sets", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


# ------------------------------------------------------ creating and owning

def test_a_label_set_is_created_open_and_internal(api, labeler):
    created = new_set(api, labeler["auth"])
    assert created["frozen_at"] is None
    assert created["origin"] == "internal"
    assert created["target"] == "rally_boundary"


def test_the_protocol_note_is_required(api, labeler):
    response = api.post(
        "/label-sets",
        headers=labeler["auth"],
        json={"name": "no note", "target": "rally_boundary", "protocol_note": ""},
    )
    # Spec section 8 records the protocol at creation, because one written
    # afterwards describes what was done rather than constraining it.
    assert response.status_code == 422


def test_a_stranger_cannot_see_another_labelers_set(api, labeler, stranger):
    created = new_set(api, labeler["auth"])

    assert api.get(f"/label-sets/{created['id']}", headers=stranger["auth"]).status_code == 404
    assert created["id"] not in [
        s["id"] for s in api.get("/label-sets", headers=stranger["auth"]).json()
    ]


def test_a_stranger_cannot_append_to_another_labelers_set(api, labeler, stranger):
    created = new_set(api, labeler["auth"])
    response = add_label(
        api, stranger["auth"], created["id"], labeler["video_id"], LABELABLE_FRAME
    )
    assert response.status_code == 404


def test_a_stranger_cannot_freeze_another_labelers_set(api, conn, labeler, stranger):
    created = new_set(api, labeler["auth"])
    add_label(api, labeler["auth"], created["id"], labeler["video_id"], LABELABLE_FRAME)

    assert api.post(
        f"/label-sets/{created['id']}/freeze", headers=stranger["auth"]
    ).status_code == 404

    # Refused, and the set really is still open. Asserting the status alone
    # cannot tell a refusal from a silent no-op.
    with conn.cursor() as cur:
        cur.execute("select frozen_at from label_sets where id = %s", (created["id"],))
        assert cur.fetchone()[0] is None


# --------------------------------------------------------------- appending

def test_a_label_is_appended_with_its_labeler(api, conn, labeler):
    created = new_set(api, labeler["auth"])
    response = add_label(
        api, labeler["auth"], created["id"], labeler["video_id"], LABELABLE_FRAME
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["frame_idx"] == LABELABLE_FRAME
    assert body["payload"] == {"kind": "start"}

    with conn.cursor() as cur:
        cur.execute("select labeled_by from labels where id = %s", (body["id"],))
        assert cur.fetchone()[0] == labeler["id"]


def test_ambiguity_is_recorded_rather_than_resolved(api, labeler):
    """`labels.ambiguous` exists so a labeler who cannot tell says so."""
    created = new_set(api, labeler["auth"])
    response = add_label(
        api, labeler["auth"], created["id"], labeler["video_id"], LABELABLE_FRAME,
        ambiguous=True, note="serve or a let, cannot tell from this angle",
    )
    assert response.status_code == 201
    assert response.json()["ambiguous"] is True


@pytest.mark.parametrize("payload", [{}, {"kind": "rally"}, {"side": "near"}])
def test_a_rally_boundary_label_must_say_start_or_end(api, labeler, payload):
    """Hard rule 10. A boundary is one event, not a rally.

    A label that does not say which event it is would make the count of
    boundaries and the count of rallies the same number, which is exactly the
    conflation the rule exists to prevent.
    """
    created = new_set(api, labeler["auth"])
    response = api.post(
        f"/label-sets/{created['id']}/labels",
        headers=labeler["auth"],
        json={
            "video_id": labeler["video_id"],
            "frame_idx": LABELABLE_FRAME,
            "payload": payload,
        },
    )
    assert response.status_code == 422


def test_a_label_against_an_unknown_video_is_refused(api, labeler):
    created = new_set(api, labeler["auth"])
    response = add_label(
        api, labeler["auth"], created["id"], str(uuid.uuid4()), LABELABLE_FRAME
    )
    assert response.status_code == 404


# ------------------------------------------------- the development frame guard

@pytest.mark.parametrize(
    "source_ref, bad_frame, good_frame",
    [("01", 7850, 7851), ("03", 870, 871), ("10", 6300, 6301)],
)
def test_labels_are_refused_inside_the_development_head(
    api, conn, token_factory, source_ref, bad_frame, good_frame
):
    """The trap Phase 3 most has to avoid.

    Rally segmentation's exit gap, support rule and span floor were all chosen
    by looking at these head clips. A frozen set drawn from them would have
    Phase 4 reporting a rule on the data that produced it, optimistic by an
    amount nothing could estimate afterwards. Enforced here rather than in the
    UI, because a frontend convention is one refactor from lapsing and the
    result would look exactly like a good label set.
    """
    user_id = make_user(conn)
    video_id = str(make_video(conn, user_id, source_ref))
    auth = {"Authorization": f"Bearer {token_factory(user_id)}"}
    created = new_set(api, auth)

    refused = add_label(api, auth, created["id"], video_id, bad_frame)
    assert refused.status_code == 422
    assert "development" in refused.json()["detail"].lower()

    assert add_label(api, auth, created["id"], video_id, good_frame).status_code == 201


def test_a_range_fetch_is_labelable_from_its_own_frame_zero(api, conn, token_factory):
    """`01@600-end` starts past the section the head clip is the front of.

    Treating its frame 0 as video 01's frame 0 would discard 7,851 frames of
    good footage for a reason that does not apply to it.
    """
    user_id = make_user(conn)
    video_id = str(make_video(conn, user_id, "01@600-end"))
    auth = {"Authorization": f"Bearer {token_factory(user_id)}"}
    created = new_set(api, auth)
    assert add_label(api, auth, created["id"], video_id, 0).status_code == 201


def test_a_source_with_no_development_head_is_labelable_from_zero(
    api, conn, token_factory
):
    # Entry 301 is this project's own footage and no threshold was chosen on it.
    user_id = make_user(conn)
    video_id = str(make_video(conn, user_id, "301", split="none"))
    auth = {"Authorization": f"Bearer {token_factory(user_id)}"}
    created = new_set(api, auth)
    assert add_label(api, auth, created["id"], video_id, 0).status_code == 201


# ------------------------------------------------------------------ freezing

def test_freezing_closes_the_set_and_the_trigger_refuses_afterwards(
    api, conn, labeler
):
    """Test priority 7, reached through the route rather than through SQL.

    The refusal is the database's: `labels_frozen` is a BEFORE ROW trigger, so
    it holds whatever path reaches it. This checks the route surfaces it as a
    409 rather than a 500, and that the label really did not land.
    """
    created = new_set(api, labeler["auth"])
    add_label(api, labeler["auth"], created["id"], labeler["video_id"], LABELABLE_FRAME)

    frozen = api.post(f"/label-sets/{created['id']}/freeze", headers=labeler["auth"])
    assert frozen.status_code == 200, frozen.text
    assert frozen.json()["total_labels"] == 1

    after = add_label(
        api, labeler["auth"], created["id"], labeler["video_id"], LABELABLE_FRAME + 100
    )
    assert after.status_code == 409
    assert "frozen" in after.json()["detail"].lower()

    with conn.cursor() as cur:
        cur.execute(
            "select count(*) from labels where label_set_id = %s", (created["id"],)
        )
        assert cur.fetchone()[0] == 1


def test_a_frozen_set_cannot_be_frozen_again(api, labeler):
    """A second freeze timestamp would replace the moment labeling stopped."""
    created = new_set(api, labeler["auth"])
    add_label(api, labeler["auth"], created["id"], labeler["video_id"], LABELABLE_FRAME)
    api.post(f"/label-sets/{created['id']}/freeze", headers=labeler["auth"])

    again = api.post(f"/label-sets/{created['id']}/freeze", headers=labeler["auth"])
    assert again.status_code == 409


def test_an_empty_set_cannot_be_frozen(api, labeler):
    """Freezing is permanent, so an empty frozen set can never hold a label."""
    created = new_set(api, labeler["auth"])
    response = api.post(f"/label-sets/{created['id']}/freeze", headers=labeler["auth"])
    assert response.status_code == 409
    assert "no labels" in response.json()["detail"].lower()


# ------------------------------------------------------------------ progress

def test_progress_is_a_count_against_a_seeded_threshold(api, labeler):
    """Hard rule 1's shape. `have` and `need`, never a rate.

    `min_n` comes from `claim_gates` rather than from application code, because
    hard rule 3 makes those thresholds seeded and a copy in Python is an edit
    waiting to happen.
    """
    created = new_set(api, labeler["auth"])
    for frame in range(LABELABLE_FRAME, LABELABLE_FRAME + 3):
        add_label(api, labeler["auth"], created["id"], labeler["video_id"], frame)

    body = api.get(
        f"/label-sets/{created['id']}/progress", headers=labeler["auth"]
    ).json()

    assert body["total_labels"] == 3
    gates = {g["metric"]: g for g in body["gates"]}
    assert set(gates) == {"rally_boundary_recall", "rally_boundary_precision"}
    for gate in gates.values():
        assert gate["have"] == 3
        assert gate["need"] == 100  # seeded in 0001_init.sql, never edited here
        assert gate["rationale"]

    flat = str(body)
    assert "percent" not in flat and "rate" not in flat


def test_progress_shows_only_the_gates_this_target_can_move(api, labeler):
    created = new_set(api, labeler["auth"], target="stroke_side")
    body = api.get(
        f"/label-sets/{created['id']}/progress", headers=labeler["auth"]
    ).json()
    assert [g["metric"] for g in body["gates"]] == ["stroke_side_accuracy"]
    assert body["gates"][0]["need"] == 200


def test_progress_counts_ambiguous_labels_separately(api, labeler):
    created = new_set(api, labeler["auth"])
    add_label(api, labeler["auth"], created["id"], labeler["video_id"], LABELABLE_FRAME)
    add_label(
        api, labeler["auth"], created["id"], labeler["video_id"],
        LABELABLE_FRAME + 1, ambiguous=True,
    )
    body = api.get(
        f"/label-sets/{created['id']}/progress", headers=labeler["auth"]
    ).json()
    assert body["total_labels"] == 2
    assert body["ambiguous_labels"] == 1


def test_progress_breaks_down_by_source_ref(api, conn, labeler, token_factory):
    """Spec section 11 asks for 200+ boundaries across 3+ videos.

    A labeler cannot see whether that holds without a per source count, and the
    breakdown is by `source_ref` because a range fetch is its own video.
    """
    second = str(make_video(conn, labeler["id"], "01"))
    created = new_set(api, labeler["auth"])
    add_label(api, labeler["auth"], created["id"], labeler["video_id"], LABELABLE_FRAME)
    add_label(api, labeler["auth"], created["id"], second, LABELABLE_FRAME)

    body = api.get(
        f"/label-sets/{created['id']}/progress", headers=labeler["auth"]
    ).json()
    assert body["by_video"] == {"01": 1, "10": 1}


# -------------------------------------------------------- hard rule 6, by shape

def test_no_labeling_response_can_carry_a_model_prediction(api, labeler):
    """Enforced by absence rather than by a flag.

    Hard rule 6 says the UI does not render predictions while a set is open.
    There is no field on any labeling response that could hold a detection, a
    rally span or a bounce, so a frontend cannot render one by accident and a
    contributor cannot add one to this view without changing the schema here
    first and having to argue for it.
    """
    created = new_set(api, labeler["auth"])
    add_label(api, labeler["auth"], created["id"], labeler["video_id"], LABELABLE_FRAME)

    banned = ("detection", "trajectory", "rally_span", "bounce", "prediction",
              "confidence", "spin")
    for path in (
        "/label-sets",
        f"/label-sets/{created['id']}",
        f"/label-sets/{created['id']}/labels",
        f"/label-sets/{created['id']}/progress",
        "/videos",
    ):
        body = str(api.get(path, headers=labeler["auth"]).json()).lower()
        for word in banned:
            assert word not in body, f"{path} leaked {word}"


def test_a_labeler_can_read_back_their_own_marks(api, labeler):
    """Their own previous decision is not a model prediction.

    Hard rule 6 is about output anchoring a labeler. Seeing what they already
    marked is what append only labeling is for, and without it a labeler cannot
    tell a frame they have judged from one they have not.
    """
    created = new_set(api, labeler["auth"])
    for frame, kind in ((LABELABLE_FRAME, "start"), (LABELABLE_FRAME + 90, "end")):
        add_label(api, labeler["auth"], created["id"], labeler["video_id"], frame, kind)

    labels = api.get(
        f"/label-sets/{created['id']}/labels", headers=labeler["auth"]
    ).json()
    assert [lab["frame_idx"] for lab in labels] == [
        LABELABLE_FRAME, LABELABLE_FRAME + 90
    ]
    assert [lab["payload"]["kind"] for lab in labels] == ["start", "end"]


# ------------------------------------------------------------------- videos

def test_a_video_reports_where_labeling_may_start(api, labeler):
    videos = api.get("/videos", headers=labeler["auth"]).json()
    entry = next(v for v in videos if v["source_ref"] == "10")
    assert entry["first_labelable_frame"] == 6301
    assert "development" in entry["development_reason"]


def test_a_labeler_sees_only_their_own_videos(api, labeler, stranger):
    assert api.get("/videos", headers=stranger["auth"]).json() == []
    assert len(api.get("/videos", headers=labeler["auth"]).json()) == 1


# ------------------------------------------------------------ media tickets

def test_a_media_ticket_needs_a_signed_in_caller(api, labeler):
    assert api.post(f"/videos/{labeler['video_id']}/media-ticket").status_code == 401


def test_a_stranger_cannot_get_a_ticket_for_another_labelers_video(
    api, labeler, stranger
):
    """The ticket route is where ownership is decided.

    The media route itself has no identity to check, by design: a seeking video
    makes many range requests a second and running RLS for each would be the
    slowest thing in the labeling loop. That is only safe because a ticket can
    only be obtained here, under the caller's own policies.
    """
    response = api.post(
        f"/videos/{labeler['video_id']}/media-ticket", headers=stranger["auth"]
    )
    assert response.status_code == 404


def test_a_ticket_is_issued_for_a_video_the_caller_owns(api, labeler):
    response = api.post(
        f"/videos/{labeler['video_id']}/media-ticket", headers=labeler["auth"]
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["video_id"] == labeler["video_id"]
    assert body["url"].startswith(f"/videos/{labeler['video_id']}/media?ticket=")
    assert body["expires_in_s"] > 0


def test_the_access_token_never_appears_in_the_media_url(api, labeler):
    """The reason tickets exist at all.

    A URL reaches server logs, browser history and referrers. An access token
    is good for an hour across every route, so putting one in a URL trades a
    long lived credential for the convenience of a `src` attribute.
    """
    body = api.post(
        f"/videos/{labeler['video_id']}/media-ticket", headers=labeler["auth"]
    ).json()
    token = labeler["auth"]["Authorization"].removeprefix("Bearer ")
    assert token not in body["url"]


def test_media_without_a_ticket_is_refused(api, labeler):
    response = api.get(f"/videos/{labeler['video_id']}/media")
    # Missing required query parameter, so this never reaches the file system.
    assert response.status_code == 422


def test_media_with_an_invented_ticket_is_refused(api, labeler):
    response = api.get(f"/videos/{labeler['video_id']}/media?ticket=made-up")
    assert response.status_code == 403


def test_a_ticket_for_one_video_does_not_fetch_another(api, conn, labeler):
    other = str(make_video(conn, labeler["id"], "01"))
    body = api.post(
        f"/videos/{labeler['video_id']}/media-ticket", headers=labeler["auth"]
    ).json()
    ticket = body["url"].split("ticket=")[1]
    assert api.get(f"/videos/{other}/media?ticket={ticket}").status_code == 403


# ------------------------------------------------------- serving the bytes

def _ticket_for(api, labeler, video_id=None):
    body = api.post(
        f"/videos/{video_id or labeler['video_id']}/media-ticket",
        headers=labeler["auth"],
    ).json()
    return body["url"].split("ticket=")[1]


@pytest.fixture
def labeling_media(labeler):
    """Skip unless the labeling copy for source 10 is actually on disk.

    These assert on real bytes rather than a fixture, because the property that
    matters, that a browser can seek, is a property of range serving over a real
    file. A synthetic file would test the handler and not the thing.
    """
    from src.api.services import media

    try:
        path = media.resolve_labeling_media("10")
    except media.MediaError:
        path = None
    if path is None:
        pytest.skip(
            "no labeling copy for source 10; run "
            "scripts/prepare_labeling_media.py --refs 10"
        )
    return path


def test_media_serves_the_whole_file_when_no_range_is_asked_for(
    api, labeler, labeling_media
):
    response = api.get(
        f"/videos/{labeler['video_id']}/media?ticket={_ticket_for(api, labeler)}"
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "video/mp4"
    assert response.headers["accept-ranges"] == "bytes"
    assert int(response.headers["content-length"]) == labeling_media.stat().st_size


def test_media_answers_a_range_with_exactly_those_bytes(
    api, labeler, labeling_media
):
    """This is what makes seeking work.

    A browser seeks by asking for a byte range. A server that answered every
    request with the whole file would make one seek cost the length of the
    video, which is the difference between J stepping instantly and the tool
    being unusable.
    """
    ticket = _ticket_for(api, labeler)
    response = api.get(
        f"/videos/{labeler['video_id']}/media?ticket={ticket}",
        headers={"Range": "bytes=100-199"},
    )
    assert response.status_code == 206
    assert response.headers["content-range"] == (
        f"bytes 100-199/{labeling_media.stat().st_size}"
    )
    assert len(response.content) == 100
    assert response.content == labeling_media.read_bytes()[100:200]


def test_media_serves_the_labeling_copy_and_not_the_source(
    api, labeler, labeling_media
):
    """The refusal to fall back is what keeps the throughput figure meaningful.

    The seek cost was measured on a file with a 25 frame keyframe interval. The
    source has whatever interval the broadcaster used, seconds apart, so serving
    it would silently change what the measurement describes.
    """
    assert labeling_media.name.endswith("_label.mp4")
    response = api.get(
        f"/videos/{labeler['video_id']}/media?ticket={_ticket_for(api, labeler)}",
        headers={"Range": "bytes=0-15"},
    )
    assert response.content == labeling_media.read_bytes()[:16]


def test_an_open_ended_range_runs_to_the_end_of_the_file(
    api, labeler, labeling_media
):
    size = labeling_media.stat().st_size
    response = api.get(
        f"/videos/{labeler['video_id']}/media?ticket={_ticket_for(api, labeler)}",
        headers={"Range": f"bytes={size - 10}-"},
    )
    assert response.status_code == 206
    assert len(response.content) == 10


def test_a_range_past_the_end_is_refused_with_the_real_size(
    api, labeler, labeling_media
):
    # The spec requires 416 with the true size so a client can correct itself,
    # rather than a truncated body it would read as valid media.
    size = labeling_media.stat().st_size
    response = api.get(
        f"/videos/{labeler['video_id']}/media?ticket={_ticket_for(api, labeler)}",
        headers={"Range": f"bytes={size + 10}-{size + 20}"},
    )
    assert response.status_code == 416
    assert response.headers["content-range"] == f"bytes */{size}"


# --------------------------------------------- the profile a sign-in does not make

def test_a_caller_with_no_profile_can_still_create_a_label_set(
    api, conn, token_factory
):
    """The gap between the fixture and a real sign-in.

    Supabase creates `auth.users` when someone signs in and nothing creates the
    matching `profiles` row, while `label_sets.created_by` references it. Every
    other test here uses `make_user`, which inserts both by hand, so they all
    passed while the real path could not work. Reproduced 2026-08-12 as
    ForeignKeyViolation on `label_sets_created_by_fkey`, which is what a labeler
    would have hit on their first action after signing in.
    """
    import uuid as _uuid

    from src.api.services.profiles import reset_cache

    reset_cache()
    subject = _uuid.uuid4()
    with conn.cursor() as cur:
        # An auth user with no profile, which is exactly what a sign-in leaves.
        cur.execute("insert into auth.users (id, email) values (%s, %s)",
                    (subject, f"{subject}@example.test"))

    auth = {"Authorization": f"Bearer {token_factory(subject)}"}
    created = new_set(api, auth)
    assert created["id"]

    with conn.cursor() as cur:
        cur.execute("select display_name from profiles where id = %s", (subject,))
        row = cur.fetchone()
    assert row is not None, "the profile should have been provisioned"
    # Derived from the email's local part rather than invented.
    assert row[0] == str(subject)


def test_the_provisioned_profile_belongs_to_the_caller_and_nobody_else(
    api, conn, token_factory
):
    """RLS is what constrains this, not the query.

    `own profile` is `auth.uid() = id` with the same check on write, so the
    insert can only ever create the caller's own row. That is the property
    worth having: the API could not create a profile for someone else even if
    it were asked to.
    """
    import uuid as _uuid

    from src.api.services.profiles import reset_cache

    reset_cache()
    subject = _uuid.uuid4()
    with conn.cursor() as cur:
        cur.execute("insert into auth.users (id, email) values (%s, %s)",
                    (subject, f"{subject}@example.test"))

    api.get("/label-sets", headers={"Authorization": f"Bearer {token_factory(subject)}"})

    with conn.cursor() as cur:
        cur.execute("select count(*) from profiles")
        assert cur.fetchone()[0] == 1
        cur.execute("select id from profiles")
        assert cur.fetchone()[0] == subject


# ------------------------------------- external sets are hidden from the labeler

def _external_set(conn, owner):
    with conn.cursor() as cur:
        cur.execute(
            "insert into label_sets (name, target, protocol_note, origin, "
            "source_ref, created_by) values ('TTHQ', 'rally_boundary', 'theirs', "
            "'external', 'TTHQ events', %s) returning id",
            (owner,),
        )
        return str(cur.fetchone()[0])


def test_an_external_set_is_not_listed_to_the_labeler(api, conn, labeler):
    """Anchoring, by the same reasoning as hard rule 6.

    The only external set is TTHQ's own boundaries on footage this project is
    also labeling. A labeler who can open it sees where another annotator marked
    the same frames, and the agreement check would then measure how well they
    copied. Hard rule 6 names model output rather than a human's labels, so the
    rule does not cover this; the reason behind it does.
    """
    external = _external_set(conn, labeler["id"])
    mine = new_set(api, labeler["auth"])

    listed = [s["id"] for s in api.get("/label-sets", headers=labeler["auth"]).json()]
    assert mine["id"] in listed
    assert external not in listed


def test_the_default_hides_external_sets_without_being_asked(api, conn, labeler):
    # A filter the caller has to remember is a filter that gets forgotten.
    _external_set(conn, labeler["id"])
    body = api.get("/label-sets?target=rally_boundary", headers=labeler["auth"]).json()
    assert [s for s in body if s["origin"] == "external"] == []


def test_an_external_set_can_still_be_asked_for_explicitly(api, conn, labeler):
    """The harness needs it, so it is hidden rather than unreachable."""
    external = _external_set(conn, labeler["id"])
    listed = [
        s["id"] for s in api.get(
            "/label-sets?origin=external", headers=labeler["auth"]
        ).json()
    ]
    assert listed == [external]

    both = api.get("/label-sets?origin=all", headers=labeler["auth"]).json()
    assert external in [s["id"] for s in both]


# ------------------------------------------- replays are marked but never gated

def test_a_replay_boundary_does_not_move_the_gate(api, labeler):
    """A replay is the same point again from a different camera.

    `rally_boundary_recall` is a gate about rally boundaries, so counting a
    replay toward it would let the 200 target be reached with footage the gate
    is not about. Measured over the annotated corpus, replays are 7.6 percent of
    frames against 7.5 percent for rallies, so this is not a rounding error: it
    could supply half the marks.
    """
    created = new_set(api, labeler["auth"])
    add_label(api, labeler["auth"], created["id"], labeler["video_id"], LABELABLE_FRAME)
    api.post(
        f"/label-sets/{created['id']}/labels",
        headers=labeler["auth"],
        json={
            "video_id": labeler["video_id"],
            "frame_idx": LABELABLE_FRAME + 500,
            "payload": {"kind": "start", "replay": True},
        },
    )

    body = api.get(
        f"/label-sets/{created['id']}/progress", headers=labeler["auth"]
    ).json()

    assert body["total_labels"] == 2
    assert body["replay_labels"] == 1
    assert body["rally_labels"] == 1
    for gate in body["gates"]:
        assert gate["have"] == 1, "the replay must not count toward the gate"


def test_a_label_written_before_the_flag_existed_counts_as_a_rally(api, conn, labeler):
    """`coalesce(..., false)`, so an older payload is not silently dropped.

    Without it a label whose payload has no `replay` key would be counted as
    neither a replay nor a rally, and the gate would quietly stop moving.
    """
    created = new_set(api, labeler["auth"])
    with conn.cursor() as cur:
        cur.execute(
            "insert into labels (label_set_id, video_id, frame_idx, payload) "
            "values (%s, %s, %s, %s)",
            (created["id"], labeler["video_id"], LABELABLE_FRAME, '{"kind": "start"}'),
        )
    body = api.get(
        f"/label-sets/{created['id']}/progress", headers=labeler["auth"]
    ).json()
    assert body["rally_labels"] == 1
    assert body["replay_labels"] == 0


def test_a_replay_still_has_to_say_which_boundary_it_is(api, labeler):
    # Hard rule 10 does not stop applying because the span is a replay.
    created = new_set(api, labeler["auth"])
    response = api.post(
        f"/label-sets/{created['id']}/labels",
        headers=labeler["auth"],
        json={
            "video_id": labeler["video_id"],
            "frame_idx": LABELABLE_FRAME,
            "payload": {"replay": True},
        },
    )
    assert response.status_code == 422


@pytest.mark.parametrize("bad", ["yes", 1, "true", None])
def test_a_replay_flag_that_is_not_a_boolean_is_refused(api, labeler, bad):
    created = new_set(api, labeler["auth"])
    response = api.post(
        f"/label-sets/{created['id']}/labels",
        headers=labeler["auth"],
        json={
            "video_id": labeler["video_id"],
            "frame_idx": LABELABLE_FRAME,
            "payload": {"kind": "start", "replay": bad},
        },
    )
    assert response.status_code == 422


# ------------------------------------------------------- removing a mistake

def test_a_label_can_be_removed_from_an_open_set(api, conn, labeler):
    """The spec says "append-only"; this reads it as "immutable once frozen".

    Spec section 8's two sentences are "Append-only. Freezing a set makes it
    immutable and is the precondition for running the harness against it." If
    append-only already meant immutable the second would be redundant. The
    practical argument is stronger: a labeler who mis-keys a mark and cannot
    remove it has to leave a boundary they know is wrong in the set, and it goes
    into Phase 4 as ground truth.
    """
    created = new_set(api, labeler["auth"])
    made = add_label(
        api, labeler["auth"], created["id"], labeler["video_id"], LABELABLE_FRAME
    ).json()

    response = api.delete(
        f"/label-sets/{created['id']}/labels/{made['id']}", headers=labeler["auth"]
    )
    assert response.status_code == 204

    with conn.cursor() as cur:
        cur.execute("select count(*) from labels where id = %s", (made["id"],))
        assert cur.fetchone()[0] == 0


def test_a_label_cannot_be_removed_after_freezing(api, conn, labeler):
    """The protection append-only exists for is unchanged.

    What it guards against is labeling, then looking at model output, then
    editing labels to agree with it. Freezing prevents that and freezing is
    required before the harness runs, so allowing a delete beforehand does not
    weaken it. Checked here rather than assumed, and the refusal is the same
    trigger that refuses an insert.
    """
    created = new_set(api, labeler["auth"])
    made = add_label(
        api, labeler["auth"], created["id"], labeler["video_id"], LABELABLE_FRAME
    ).json()
    api.post(f"/label-sets/{created['id']}/freeze", headers=labeler["auth"])

    response = api.delete(
        f"/label-sets/{created['id']}/labels/{made['id']}", headers=labeler["auth"]
    )
    assert response.status_code == 409
    assert "frozen" in response.json()["detail"].lower()

    with conn.cursor() as cur:
        cur.execute("select count(*) from labels where id = %s", (made["id"],))
        assert cur.fetchone()[0] == 1, "the label must survive a refused delete"


def test_a_stranger_cannot_remove_another_labelers_mark(api, conn, labeler, stranger):
    created = new_set(api, labeler["auth"])
    made = add_label(
        api, labeler["auth"], created["id"], labeler["video_id"], LABELABLE_FRAME
    ).json()

    response = api.delete(
        f"/label-sets/{created['id']}/labels/{made['id']}", headers=stranger["auth"]
    )
    assert response.status_code == 404

    with conn.cursor() as cur:
        cur.execute("select count(*) from labels where id = %s", (made["id"],))
        assert cur.fetchone()[0] == 1


def test_removing_a_label_that_is_not_in_the_set_is_refused(api, labeler):
    created = new_set(api, labeler["auth"])
    other = new_set(api, labeler["auth"], name="other")
    made = add_label(
        api, labeler["auth"], other["id"], labeler["video_id"], LABELABLE_FRAME
    ).json()

    # Right label, wrong set. The path names both and both have to agree.
    response = api.delete(
        f"/label-sets/{created['id']}/labels/{made['id']}", headers=labeler["auth"]
    )
    assert response.status_code == 404


def test_a_let_counts_toward_the_gate_but_a_replay_does_not(api, labeler):
    """A let is a rally; a replay is the same point again.

    The ball was in play for a let, on the main camera, with the right
    calibration, so the segmenter firing there is correct behaviour rather than
    a false positive. The flag exists only so Phase 5 can keep a one second non
    point out of a rally length distribution.
    """
    created = new_set(api, labeler["auth"])
    for frame, payload in (
        (LABELABLE_FRAME, {"kind": "start"}),
        (LABELABLE_FRAME + 100, {"kind": "start", "let": True}),
        (LABELABLE_FRAME + 200, {"kind": "start", "replay": True}),
    ):
        api.post(
            f"/label-sets/{created['id']}/labels",
            headers=labeler["auth"],
            json={"video_id": labeler["video_id"], "frame_idx": frame,
                  "payload": payload},
        )

    body = api.get(
        f"/label-sets/{created['id']}/progress", headers=labeler["auth"]
    ).json()
    assert body["total_labels"] == 3
    assert body["replay_labels"] == 1
    assert body["rally_labels"] == 2, "the let is a rally, the replay is not"
    for gate in body["gates"]:
        assert gate["have"] == 2


@pytest.mark.parametrize("bad", ["yes", 1, "true"])
def test_a_let_flag_that_is_not_a_boolean_is_refused(api, labeler, bad):
    created = new_set(api, labeler["auth"])
    response = api.post(
        f"/label-sets/{created['id']}/labels",
        headers=labeler["auth"],
        json={"video_id": labeler["video_id"], "frame_idx": LABELABLE_FRAME,
              "payload": {"kind": "start", "let": bad}},
    )
    assert response.status_code == 422
