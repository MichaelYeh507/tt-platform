"""Making sure a verified caller has a `profiles` row before they need one.

**The gap this closes.** Supabase creates an `auth.users` row when someone signs
in. Nothing creates the matching `profiles` row, because `0001_init.sql` declares
`profiles.id references auth.users(id)` and stops there: there is no trigger on
the auth schema, and the test fixture's `make_user` inserts both rows by hand.
So the fixture is more generous than reality, and every route test passed while
the real path could not work.

Reproduced against the scratch database on 2026-08-12: a fresh auth user with no
profile, creating a label set, gets

    ForeignKeyViolation: insert or update on table "label_sets" violates
    foreign key constraint "label_sets_created_by_fkey"

which is the first thing a labeler would do after signing in.

**Why here and not a trigger on `auth.users`.** The canonical Supabase answer is
an `after insert` trigger on `auth.users`. This project has a hard rule's worth of
caution about writing to that schema: `0000_local_auth_shim.sql` exists precisely
because replacing something in `auth` is invisible to a `drop schema public` and
survives every reset, and its own comments spend thirty lines on how dangerous
that is. A trigger is not the shim, but it is the same schema and the same
property of surviving a rebuild. Doing it in the API keeps every object this
project owns inside `public`, where the migrations can see it.

**Why it is safe to create a row for whoever is asking.** The subject has already
been through `TokenVerifier.verify`: signature, algorithm, expiry, audience and
issuer. An unverified request never reaches this module. Creating a profile for a
verified subject is recording a fact Supabase already established, not granting
anything: the row carries no privileges, and RLS still decides what it can see.
"""

from __future__ import annotations

import threading
from typing import Optional

import psycopg

from src.api.auth import Identity

# Subjects known to have a profile, so the common request does no extra write.
# Process local and only ever a cache of "already done", so a stale entry after
# a database reset costs one foreign key error rather than a wrong answer.
_seen: set[str] = set()
_lock = threading.Lock()


def reset_cache() -> None:
    """Forget which subjects have been provisioned. For tests."""
    with _lock:
        _seen.clear()


def _display_name(identity: Identity) -> str:
    """Something readable, without inventing a name.

    The local part of the email when there is one, else the subject. Falling
    back to the uuid is deliberate: `display_name` is `not null`, and a
    placeholder like "Unknown" would be a fact nobody established.
    """
    email = identity.email
    if email and "@" in email:
        return email.split("@", 1)[0][:100]
    return identity.subject


def ensure_profile(cur: psycopg.Cursor, identity: Identity) -> bool:
    """Create this caller's profile if it does not exist. Returns whether it ran.

    Idempotent through `on conflict do nothing` rather than through a prior
    select, so two requests arriving together cannot both decide to insert.

    Runs as the caller, so RLS applies. The `own profile` policy in
    `0002_rls.sql` is `auth.uid() = id` with the same check on write, which
    permits exactly this row and no other. That is the property worth having:
    the API cannot create a profile for anyone but the caller even if asked to.
    """
    with _lock:
        if identity.subject in _seen:
            return False

    cur.execute(
        "insert into profiles (id, display_name) values (%s, %s) "
        "on conflict (id) do nothing",
        (identity.subject, _display_name(identity)),
    )

    with _lock:
        _seen.add(identity.subject)
    return True
