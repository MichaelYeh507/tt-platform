"""Verifying a Supabase access token, so the database can be told who is asking.

This project's Supabase project signs access tokens **asymmetrically**, ES256,
and publishes the public half at `/auth/v1/.well-known/jwks.json`. Read from the
endpoint on 2026-08-12 rather than assumed: one key, `kty` EC, `alg` ES256,
`use` sig. That is worth stating because the older Supabase arrangement is a
shared HS256 secret, and code written for it would have to hold a signing key
that can also *mint* tokens. Here the API holds only a public key, so a leak of
everything this process knows still does not let anyone forge an identity.

What verification is for. The API does not enforce access itself; it hands the
verified identity to Postgres and lets the policies in `0002_rls.sql` decide.
`auth.uid()` on this project reads, in order:

    coalesce(nullif(current_setting('request.jwt.claim.sub', true), ''),
             nullif(current_setting('request.jwt.claims', true), '')::jsonb ->> 'sub')

so a request that sets neither is anonymous and one that sets a claim it did not
verify is whoever it says it is. That is the whole reason this module exists,
and it is why `verify` raises rather than returning a default on any failure.

The key resolver is injectable so tests can exercise this exact code against a
locally generated EC keypair. A test that skipped verification and pushed a
claims dict straight into the GUC would be testing the fixture.
"""

from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional

import jwt
from jwt import PyJWKClient

# Supabase issues access tokens with this audience for a signed-in user. An
# anon key is a different token with `aud` of anon, and it must not be accepted
# as a user: it is a shared public credential, not an identity.
EXPECTED_AUDIENCE = "authenticated"


class AuthError(Exception):
    """A token that cannot be trusted. Carries no detail about why.

    Deliberately uniform. Distinguishing "expired" from "bad signature" from
    "unknown key" in a response body tells an attacker which half of a forgery
    attempt worked, and none of it helps a legitimate client, which can only
    ever sign in again.
    """


@dataclass(frozen=True)
class Identity:
    """A verified caller.

    `claims` is kept whole because it is what gets handed to Postgres. Rebuilding
    a claims object from selected fields would mean the API's idea of the caller
    and the database's could drift, and RLS would be filtering on the second one.
    """

    subject: str
    role: str
    email: Optional[str]
    claims: dict[str, Any]

    def claims_json(self) -> str:
        return json.dumps(self.claims, separators=(",", ":"), sort_keys=True)


def supabase_url() -> str:
    from src.db import _load_dotenv_once

    _load_dotenv_once()
    url = os.environ.get("SUPABASE_URL")
    if not url:
        raise RuntimeError(
            "SUPABASE_URL is not set. It is the project URL from Supabase "
            "Settings, API, and the API needs it to find the JWKS endpoint that "
            "carries the public half of the token signing key."
        )
    return url.rstrip("/")


def jwks_url(base: Optional[str] = None) -> str:
    return f"{base or supabase_url()}/auth/v1/.well-known/jwks.json"


def issuer(base: Optional[str] = None) -> str:
    return f"{base or supabase_url()}/auth/v1"


class _RemoteKeys:
    """The project's JWKS, fetched once and cached.

    `PyJWKClient` already caches and already refetches when it meets an unknown
    `kid`, which is what makes key rotation survivable without a restart. The
    wrapper exists to keep construction lazy, because importing this module must
    not require a network round trip, and a test that never touches a remote key
    must not be able to make one by accident.
    """

    def __init__(self, url: str) -> None:
        self._url = url
        self._client: Optional[PyJWKClient] = None
        self._lock = threading.Lock()

    def __call__(self, token: str):
        with self._lock:
            if self._client is None:
                self._client = PyJWKClient(self._url, cache_keys=True)
        return self._client.get_signing_key_from_jwt(token).key


KeyResolver = Callable[[str], Any]


class TokenVerifier:
    """Turns a bearer token into an `Identity`, or raises.

    Every check here is one an attacker would otherwise choose for us:

    - the signature, against a key we did not receive from the token holder;
    - `alg`, pinned, so a token claiming `none` or claiming HS256 against a
      public key we published cannot be presented as valid;
    - `exp`, so a token that leaked stays useful for an hour and not forever;
    - `aud`, so an anon key cannot stand in for a user;
    - `iss`, so a token minted by some other Supabase project is not accepted
      here just because it verifies against a key with the same shape.
    """

    def __init__(
        self,
        key_resolver: KeyResolver,
        expected_issuer: Optional[str] = None,
        algorithms: tuple[str, ...] = ("ES256",),
        leeway_s: float = 5.0,
    ) -> None:
        self._resolve = key_resolver
        self._issuer = expected_issuer
        self._algorithms = list(algorithms)
        self._leeway = leeway_s

    def verify(self, token: str) -> Identity:
        if not token or not token.strip():
            raise AuthError("no token")
        try:
            key = self._resolve(token)
            claims = jwt.decode(
                token,
                key=key,
                algorithms=self._algorithms,
                audience=EXPECTED_AUDIENCE,
                issuer=self._issuer,
                leeway=self._leeway,
                options={"require": ["exp", "sub", "aud"]},
            )
        except AuthError:
            raise
        except Exception as exc:  # noqa: BLE001 - every failure is one failure
            raise AuthError("token rejected") from exc

        subject = claims.get("sub")
        if not subject:
            raise AuthError("token has no subject")

        # The role travels into `request.jwt.claims` and `auth.role()` reads it,
        # so a token asking to be `service_role` would be asking to bypass every
        # policy. The API refuses rather than passing it on: elevation is a
        # deployment decision, never a claim in a request.
        role = claims.get("role") or EXPECTED_AUDIENCE
        if role != EXPECTED_AUDIENCE:
            raise AuthError("unexpected role")

        return Identity(
            subject=str(subject),
            role=role,
            email=claims.get("email"),
            claims=claims,
        )


_default_verifier: Optional[TokenVerifier] = None
_default_lock = threading.Lock()


def default_verifier() -> TokenVerifier:
    """The verifier pointed at this project's real JWKS."""
    global _default_verifier
    with _default_lock:
        if _default_verifier is None:
            base = supabase_url()
            _default_verifier = TokenVerifier(
                key_resolver=_RemoteKeys(jwks_url(base)),
                expected_issuer=issuer(base),
            )
        return _default_verifier


def reset_default_verifier() -> None:
    """Drop the cached verifier. For tests that change the environment."""
    global _default_verifier
    with _default_lock:
        _default_verifier = None


def bearer_token(header: Optional[str]) -> str:
    """The token out of an Authorization header, or raise."""
    if not header:
        raise AuthError("no authorization header")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        raise AuthError("authorization header is not a bearer token")
    return token.strip()
