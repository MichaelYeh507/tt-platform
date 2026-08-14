"""Short lived tickets that let a `<video>` element fetch media.

The problem. Every other route authenticates with a bearer token in an
`Authorization` header. A `<video src=...>` cannot send one: the element makes
its own requests, including the range requests that make seeking work, and there
is no way to attach a header to them.

The obvious workaround is to put the access token in the query string. That
works and it is a bad idea, because a URL is the least private part of a
request: it lands in server access logs, in browser history, and in the
`Referer` of anything the page later loads. A Supabase access token is good for
an hour across the whole API, so leaking one is not a small thing.

So a ticket instead. It is opaque, random, single purpose and short lived: it
names one video, it was issued to one subject, it expires in minutes, and it can
do nothing except fetch that video's bytes. Leaking one costs the ability to
watch footage that is already on the labeler's screen.

**This store is in memory, so it is per process.** That is honest for the
deployment this serves, one uvicorn process on a laptop next to the labeler.
Running more than one worker would make a ticket issued by one fail against
another, and the symptom would be a video that intermittently refuses to load.
If this ever runs behind more than one process, the fix is a signed ticket
rather than a stored one, and this docstring is where to start.
"""

from __future__ import annotations

import secrets
import threading
import time
from dataclasses import dataclass, replace
from typing import Optional

# Long enough to open a video and start labeling, short enough that a ticket
# found in a log later is worthless. Measured from the last use rather than from
# issue: see `resolve` below.
TICKET_LIFETIME_S = 15 * 60

# A bound so a long lived process cannot accumulate tickets without limit. Far
# above what one labeler generates, and the sweep below usually keeps the store
# far smaller than this.
MAX_TICKETS = 2048


@dataclass(frozen=True)
class Ticket:
    video_id: str
    subject: str
    expires_at: float

    def valid_for(self, video_id: str, now: float) -> bool:
        return self.video_id == video_id and now < self.expires_at


class TicketStore:
    def __init__(self, lifetime_s: float = TICKET_LIFETIME_S) -> None:
        self._lifetime = lifetime_s
        self._tickets: dict[str, Ticket] = {}
        self._lock = threading.Lock()

    def issue(self, video_id: str, subject: str, now: Optional[float] = None) -> str:
        now = time.time() if now is None else now
        # 32 bytes from the system CSPRNG. Guessing one is not a threat model
        # anybody needs to think about again.
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._sweep(now)
            if len(self._tickets) >= MAX_TICKETS:
                # Drop the oldest rather than refuse. A ticket is cheap to
                # reissue and refusing would break labeling for a reason the
                # labeler cannot act on.
                oldest = min(self._tickets, key=lambda k: self._tickets[k].expires_at)
                self._tickets.pop(oldest, None)
            self._tickets[token] = Ticket(
                video_id=video_id, subject=subject, expires_at=now + self._lifetime
            )
        return token

    def resolve(
        self, token: str, video_id: str, now: Optional[float] = None
    ) -> Optional[Ticket]:
        """The ticket if it is valid for this video, else None. **Using it renews it.**

        Checking the video id matters: without it a ticket for footage the
        holder may see would fetch any video, and `videos` is filtered by RLS
        precisely so that it cannot.

        **The expiry slides, and that was a change made on 2026-08-13 after the
        fixed one broke labeling.** A ticket lives in the `<video>` element's
        `src`, so replacing it means re-pointing the element, which reloads the
        media and drops the playhead. With a fixed lifetime every labeling
        session therefore died at fifteen minutes: the element could no longer
        fetch any range it had not already buffered, seeks into unbuffered
        footage never completed, and the tool went silently unresponsive. That is
        a hard ceiling of fifteen minutes on a task budgeted at eighty.

        Sliding it keeps the property the fixed lifetime was for. What that
        property actually is: a ticket found in a log later is worthless. It
        still is, fifteen minutes after the session that was using it stops. What
        it is not is a bound on session length, which it was never meant to be
        and which the module docstring already said it was not.

        A ticket can still do nothing but fetch the bytes of one video that the
        holder was entitled to see when it was issued, for as long as they are
        actively watching it.
        """
        now = time.time() if now is None else now
        with self._lock:
            ticket = self._tickets.get(token)
            if ticket is None:
                return None
            if not ticket.valid_for(video_id, now):
                if now >= ticket.expires_at:
                    self._tickets.pop(token, None)
                return None
            renewed = replace(ticket, expires_at=now + self._lifetime)
            self._tickets[token] = renewed
            return renewed

    def _sweep(self, now: float) -> None:
        expired = [k for k, v in self._tickets.items() if now >= v.expires_at]
        for key in expired:
            self._tickets.pop(key, None)

    def __len__(self) -> int:
        with self._lock:
            return len(self._tickets)


_store = TicketStore()


def store() -> TicketStore:
    return _store
