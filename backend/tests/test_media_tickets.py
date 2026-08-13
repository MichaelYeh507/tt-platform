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


def test_an_expired_ticket_does_not_resolve(store):
    token = store.issue(VIDEO, SUBJECT, now=1000.0)
    assert store.resolve(token, VIDEO, now=1059.9) is not None
    assert store.resolve(token, VIDEO, now=1060.1) is None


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
