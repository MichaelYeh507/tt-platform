"""Media tickets, which exist so an access token never enters a URL.

A `<video>` element cannot send an Authorization header. The tempting
workaround is to put the Supabase access token in the query string, and that is
a bad trade: a URL is the least private part of a request, landing in server
logs, browser history and the `Referer` of anything the page later loads, while
an access token is good for an hour across the whole API.

A ticket is the narrow alternative. It names one video, it expires in minutes,
and fetching bytes is all it can do. These tests are mostly about that
narrowness holding.

No database and no network.
"""

from __future__ import annotations

import pytest

from src.api.services.media_tickets import (
    MAX_TICKETS,
    TICKET_LIFETIME_S,
    TicketStore,
)

VIDEO = "8f14e45f-ceea-467a-9f6b-3d0f6c5f1b2a"
OTHER = "1c383cd3-0b3f-4a1e-9c2b-7e6d5a4f3b21"
SUBJECT = "6f1b7a5e-2d3c-4f8a-9b1e-0c7d5a4e3b2f"


@pytest.fixture
def store():
    return TicketStore(lifetime_s=60)


def test_a_fresh_ticket_resolves_for_its_own_video(store):
    token = store.issue(VIDEO, SUBJECT, now=1000.0)
    ticket = store.resolve(token, VIDEO, now=1000.0)
    assert ticket is not None
    assert ticket.video_id == VIDEO
    assert ticket.subject == SUBJECT


def test_a_ticket_does_not_work_for_another_video(store):
    """The narrowness that makes a ticket acceptable at all.

    `videos` is filtered by RLS precisely so a labeler cannot reach footage that
    is not theirs. Without this check a ticket for one video would fetch any
    video, and the media route has no identity of its own to fall back on.
    """
    token = store.issue(VIDEO, SUBJECT, now=1000.0)
    assert store.resolve(token, OTHER, now=1000.0) is None


def test_an_unused_ticket_expires_on_schedule(store):
    """Never resolved in between, so nothing renews it."""
    token = store.issue(VIDEO, SUBJECT, now=1000.0)
    assert store.resolve(token, VIDEO, now=1060.1) is None


def test_using_a_ticket_renews_it(store):
    """The expiry is measured from the last use, not from issue.

    This replaced a test asserting the opposite on 2026-08-13, because the
    behaviour it described is what broke labeling. A ticket lives in the
    `<video>` element's `src`, so replacing one means re-pointing the element,
    which reloads the media and drops the playhead. A fixed lifetime therefore
    put a hard fifteen minute ceiling on a labeling session: past it the element
    could fetch no range it had not already buffered, and a seek into unbuffered
    footage never completed at all.

    Not loosened. The old assertion is still here, as the test above, for the
    case it is actually about: a ticket nobody is using.
    """
    token = store.issue(VIDEO, SUBJECT, now=1000.0)
    # A seek at 59 seconds, one second inside the original expiry.
    assert store.resolve(token, VIDEO, now=1059.0) is not None
    # Which buys another full lifetime from that moment, so this resolves where
    # the fixed expiry at 1060 would have refused it.
    assert store.resolve(token, VIDEO, now=1110.0) is not None


def test_a_renewed_ticket_still_dies_when_the_session_stops(store):
    """Which is the property the short lifetime was ever for.

    A ticket found in a log is worthless once the labeler stops using it. That
    holds under a sliding expiry; what does not hold, and was never intended to,
    is a bound on how long somebody may label.
    """
    token = store.issue(VIDEO, SUBJECT, now=1000.0)
    assert store.resolve(token, VIDEO, now=1050.0) is not None
    assert store.resolve(token, VIDEO, now=1110.1) is None


def test_renewal_does_not_widen_what_a_ticket_can_reach(store):
    """Renewing extends the clock and nothing else.

    Worth pinning separately because the renewal rewrites the stored record, and
    a `replace` that lost the video id would hand out a ticket good for any
    video while every expiry test above went on passing.
    """
    token = store.issue(VIDEO, SUBJECT, now=1000.0)
    # Each step is inside the 60 second fixture lifetime, so every one of them
    # renews rather than expiring, which is the path being checked.
    for moment in (1000.0, 1050.0, 1100.0, 1150.0):
        ticket = store.resolve(token, VIDEO, now=moment)
        assert ticket is not None
        assert ticket.video_id == VIDEO
        assert ticket.subject == SUBJECT
        assert store.resolve(token, OTHER, now=moment) is None


def test_an_unknown_ticket_does_not_resolve(store):
    assert store.resolve("not-a-ticket", VIDEO, now=1000.0) is None


def test_an_expired_ticket_is_dropped_rather_than_kept(store):
    token = store.issue(VIDEO, SUBJECT, now=1000.0)
    store.resolve(token, VIDEO, now=2000.0)
    # Even winding the clock back does not bring it back: it is gone, not just
    # judged expired, so a process running for days does not accumulate them.
    assert store.resolve(token, VIDEO, now=1000.0) is None


def test_two_tickets_are_never_the_same(store):
    tokens = {store.issue(VIDEO, SUBJECT, now=1000.0) for _ in range(500)}
    assert len(tokens) == 500


def test_a_ticket_is_long_enough_that_guessing_is_not_a_threat(store):
    # 32 bytes from the system CSPRNG, url-safe base64, so about 43 characters.
    token = store.issue(VIDEO, SUBJECT, now=1000.0)
    assert len(token) >= 40


def test_issuing_sweeps_what_has_expired(store):
    for _ in range(10):
        store.issue(VIDEO, SUBJECT, now=1000.0)
    assert len(store) == 10
    store.issue(VIDEO, SUBJECT, now=2000.0)
    assert len(store) == 1


def test_the_store_is_bounded(store):
    """A ticket is cheap to reissue and refusing would break labeling.

    So the oldest is dropped rather than the newest refused, and the bound is
    far above what one labeler generates.
    """
    for index in range(MAX_TICKETS + 50):
        # All within the lifetime, so nothing is swept and only the bound acts.
        store.issue(VIDEO, SUBJECT, now=1000.0 + index * 0.001)
    assert len(store) <= MAX_TICKETS


def test_the_default_lifetime_is_minutes_not_hours():
    """The whole point is that it outlives a Supabase access token by nothing.

    A token is good for an hour; this is good for fifteen minutes and for one
    video. If this number ever grew past the token's lifetime the ticket would
    be the weaker credential and the trade would have reversed.
    """
    assert 60 <= TICKET_LIFETIME_S <= 30 * 60
