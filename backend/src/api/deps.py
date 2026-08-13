"""Request scoped dependencies: who is asking, and a cursor that says so.

Kept separate from `app.py` so a route module can import the identity dependency
without importing the application, and separate from `auth.py` so that module
stays free of FastAPI and can be tested as plain functions.
"""

from __future__ import annotations

from typing import Iterator, Optional

import psycopg
from fastapi import Depends, Header, HTTPException, Request, status

from src.api import db as api_db
from src.api.auth import AuthError, Identity, TokenVerifier, bearer_token, default_verifier
from src.api.services.profiles import ensure_profile

UNAUTHORIZED = HTTPException(
    status_code=status.HTTP_401_UNAUTHORIZED,
    detail="not signed in",
    headers={"WWW-Authenticate": "Bearer"},
)


def verifier_for(request: Request) -> TokenVerifier:
    """The app's verifier, or the real one.

    `app.state.token_verifier` is how a test points this at a locally generated
    keypair. It is deliberately not an environment variable: a switch that turns
    off signature checking must not be reachable from configuration on a running
    deployment.
    """
    configured = getattr(request.app.state, "token_verifier", None)
    return configured or default_verifier()


def current_identity(
    request: Request,
    authorization: Optional[str] = Header(default=None),
) -> Identity:
    """The verified caller, or 401. Never returns an unverified identity."""
    try:
        return verifier_for(request).verify(bearer_token(authorization))
    except AuthError:
        raise UNAUTHORIZED from None


def optional_identity(
    request: Request,
    authorization: Optional[str] = Header(default=None),
) -> Optional[Identity]:
    """The verified caller, or None. For routes that are readable signed out.

    A malformed or expired token still yields None rather than 401, because the
    caller is then simply anonymous and RLS will decide what that can see. What
    it must never do is yield an identity, and it cannot: every path goes
    through `verify`.
    """
    if not authorization:
        return None
    try:
        return verifier_for(request).verify(bearer_token(authorization))
    except AuthError:
        return None


def db_cursor(
    identity: Identity = Depends(current_identity),
) -> Iterator[psycopg.Cursor]:
    """A cursor inside a transaction running as the caller.

    Every query a route makes through this is filtered by the policies in
    `0002_rls.sql`. The route does not check ownership itself, and should not:
    two places deciding the same thing is how they come to disagree.

    The caller's `profiles` row is created here if it is missing, because
    Supabase creates `auth.users` on sign in and nothing creates the profile,
    while `label_sets.created_by` and `videos.created_by` both reference it.
    See `services/profiles.py`. It happens inside the request's own transaction,
    so a request that later fails leaves no profile behind, and it is skipped
    after the first time per subject.
    """
    with api_db.as_identity(identity) as cur:
        ensure_profile(cur, identity)
        yield cur
