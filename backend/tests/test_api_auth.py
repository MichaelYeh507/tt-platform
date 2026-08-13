"""Token verification, which is the only thing standing between a request and
an identity the database will trust.

The API does not enforce access itself. It verifies who is asking and hands that
to Postgres, which applies `0002_rls.sql`. So every policy in that migration
rests on this module refusing a token it should refuse, and each test below is
one way an attacker would otherwise get to choose their own `auth.uid()`.

No database and no network. The fixtures generate a real P-256 keypair and sign
real ES256 tokens, so what runs here is `TokenVerifier.verify` rather than a
stand-in for it.
"""

from __future__ import annotations

import datetime as dt

import pytest

from src.api.auth import (
    AuthError,
    Identity,
    TokenVerifier,
    bearer_token,
    issuer,
    jwks_url,
)
from tests.conftest import TEST_ISSUER

jwt = pytest.importorskip("jwt")


SUBJECT = "6f1b7a5e-2d3c-4f8a-9b1e-0c7d5a4e3b2f"


# ------------------------------------------------------------- the happy path

def test_a_well_formed_token_yields_its_subject(verifier, token_factory):
    identity = verifier.verify(token_factory(SUBJECT))
    assert isinstance(identity, Identity)
    assert identity.subject == SUBJECT
    assert identity.role == "authenticated"


def test_the_whole_claims_object_travels_with_the_identity(verifier, token_factory):
    """The claims go to Postgres verbatim.

    Rebuilding them from selected fields would let the API's idea of the caller
    and the database's drift apart, and RLS would then be filtering on the
    second one.
    """
    identity = verifier.verify(token_factory(SUBJECT))
    assert identity.claims["sub"] == SUBJECT
    assert identity.claims["iss"] == TEST_ISSUER
    assert '"sub":"' + SUBJECT + '"' in identity.claims_json()


def test_claims_json_is_stable_for_the_same_token(verifier, token_factory):
    # It is written into a GUC on every request, so an unstable encoding would
    # make otherwise identical requests differ for no reason.
    token = token_factory(SUBJECT)
    assert verifier.verify(token).claims_json() == verifier.verify(token).claims_json()


# --------------------------------------------------------- signature and alg

def test_a_token_signed_by_another_key_is_refused(verifier, token_factory):
    ec = pytest.importorskip("cryptography.hazmat.primitives.asymmetric.ec")
    attacker = ec.generate_private_key(ec.SECP256R1())
    with pytest.raises(AuthError):
        verifier.verify(token_factory(SUBJECT, key=attacker))


def test_an_unsigned_token_is_refused(verifier):
    """`alg: none` is the oldest JWT attack and it costs nothing to close."""
    unsigned = jwt.encode(
        {"sub": SUBJECT, "role": "authenticated", "aud": "authenticated",
         "iss": TEST_ISSUER,
         "exp": int((dt.datetime.now(dt.timezone.utc)
                     + dt.timedelta(hours=1)).timestamp())},
        key=None,
        algorithm="none",
    )
    with pytest.raises(AuthError):
        verifier.verify(unsigned)


def test_an_hmac_token_signed_with_the_public_key_is_refused(verifier, signing_key):
    """Algorithm confusion, and the reason `algorithms` is pinned to ES256.

    The public key is published at the JWKS endpoint. If HS256 were accepted,
    anyone could take that public value, use it as an HMAC secret, and mint a
    token that verifies. Pinning the algorithm is what makes publishing the key
    safe.

    The token is assembled by hand because PyJWT refuses to sign with a PEM
    public key, which is a guard on the signing side. An attacker has no such
    guard, so the test does what they would do: base64url the two segments and
    HMAC them directly.
    """
    import base64
    import hashlib
    import hmac
    import json as _json

    from cryptography.hazmat.primitives import serialization

    public_pem = signing_key.public_key().public_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )

    def segment(payload: dict) -> bytes:
        raw = _json.dumps(payload, separators=(",", ":")).encode()
        return base64.urlsafe_b64encode(raw).rstrip(b"=")

    header = segment({"alg": "HS256", "typ": "JWT"})
    claims = segment({
        "sub": SUBJECT, "role": "authenticated", "aud": "authenticated",
        "iss": TEST_ISSUER,
        "exp": int((dt.datetime.now(dt.timezone.utc)
                    + dt.timedelta(hours=1)).timestamp()),
    })
    signing_input = header + b"." + claims
    signature = base64.urlsafe_b64encode(
        hmac.new(public_pem, signing_input, hashlib.sha256).digest()
    ).rstrip(b"=")
    forged = (signing_input + b"." + signature).decode()

    # The forgery is well formed: its signature really does verify as HS256
    # over the published public key, so a verifier that trusted the header's
    # `alg` and reached for the same key material would accept it. Checked with
    # hmac directly, because PyJWT refuses a PEM key on the decode side too and
    # would otherwise be the thing under test rather than our verifier.
    assert hmac.compare_digest(
        signature,
        base64.urlsafe_b64encode(
            hmac.new(public_pem, signing_input, hashlib.sha256).digest()
        ).rstrip(b"="),
    )
    assert _json.loads(base64.urlsafe_b64decode(header + b"=="))["alg"] == "HS256"

    with pytest.raises(AuthError):
        verifier.verify(forged)


def test_a_tampered_payload_is_refused(verifier, token_factory):
    token = token_factory(SUBJECT)
    header, payload, signature = token.split(".")
    other = token_factory("11111111-1111-4111-8111-111111111111")
    with pytest.raises(AuthError):
        verifier.verify(f"{header}.{other.split('.')[1]}.{signature}")


# ------------------------------------------------------------------ lifetime

def test_an_expired_token_is_refused(verifier, token_factory):
    with pytest.raises(AuthError):
        verifier.verify(token_factory(SUBJECT, expires_in_s=-3600))


def test_a_token_with_no_expiry_is_refused(verifier, token_factory):
    """A token that never expires is a password that cannot be changed."""
    with pytest.raises(AuthError):
        verifier.verify(token_factory(SUBJECT, drop=("exp",)))


def test_a_token_that_expired_a_moment_ago_is_still_accepted(verifier, token_factory):
    # Small clock skew between the signer and this machine is normal, and
    # rejecting on it would sign people out at random.
    assert verifier.verify(token_factory(SUBJECT, expires_in_s=-1)).subject == SUBJECT


# ------------------------------------------------------- audience and issuer

def test_an_anon_token_cannot_stand_in_for_a_user(verifier, token_factory):
    """The anon key is a shared public credential, not an identity.

    Accepting it would give every unauthenticated visitor the same `auth.uid()`,
    and RLS would treat them as one owner.
    """
    with pytest.raises(AuthError):
        verifier.verify(token_factory(SUBJECT, audience="anon", role="anon"))


def test_a_token_from_another_supabase_project_is_refused(verifier, token_factory):
    with pytest.raises(AuthError):
        verifier.verify(token_factory(SUBJECT, issuer="https://elsewhere/auth/v1"))


def test_a_token_asking_to_be_service_role_is_refused(verifier, token_factory):
    """`service_role` bypasses RLS, so this is the one claim that must never
    be honoured from a request.

    The evidence tables have SELECT policies and no write policy at all, and the
    harness writes them as `service_role`. A request that could name that role
    would be a path from a browser to a row in `eval_runs`, which is the exact
    thing spec section 7 says does not exist.
    """
    with pytest.raises(AuthError):
        verifier.verify(token_factory(SUBJECT, role="service_role"))


def test_a_token_with_no_subject_is_refused(verifier, token_factory):
    with pytest.raises(AuthError):
        verifier.verify(token_factory(SUBJECT, drop=("sub",)))


# ------------------------------------------------------------------- headers

@pytest.mark.parametrize(
    "header",
    [None, "", "Bearer", "Bearer   ", "Basic abc", "abc", "bearer"],
)
def test_a_header_that_is_not_a_bearer_token_is_refused(header):
    with pytest.raises(AuthError):
        bearer_token(header)


@pytest.mark.parametrize("scheme", ["Bearer", "bearer", "BEARER"])
def test_the_bearer_scheme_is_case_insensitive(scheme):
    assert bearer_token(f"{scheme} abc.def.ghi") == "abc.def.ghi"


def test_an_empty_token_is_refused(verifier):
    with pytest.raises(AuthError):
        verifier.verify("")


def test_a_token_that_is_not_a_jwt_at_all_is_refused(verifier):
    with pytest.raises(AuthError):
        verifier.verify("not-a-token")


# ------------------------------------------------------------------- wiring

def test_the_jwks_and_issuer_urls_are_built_from_the_project_url():
    base = "https://example.supabase.co"
    assert jwks_url(base) == f"{base}/auth/v1/.well-known/jwks.json"
    assert issuer(base) == f"{base}/auth/v1"


def test_a_verifier_never_consults_the_network_for_a_local_key(signing_key):
    """Construction must not fetch, or importing this module would need a
    network and a test would silently reach the real project."""
    calls = []

    def resolver(token):
        calls.append(token)
        return signing_key.public_key()

    TokenVerifier(key_resolver=resolver, expected_issuer=TEST_ISSUER)
    assert calls == []


def test_the_error_says_nothing_about_which_check_failed(verifier, token_factory):
    """Uniform failure, on purpose.

    Distinguishing expired from bad signature from unknown key tells an attacker
    which half of a forgery worked, and helps a legitimate client not at all,
    since its only move either way is to sign in again.
    """
    messages = set()
    for bad in (
        token_factory(SUBJECT, expires_in_s=-3600),
        token_factory(SUBJECT, issuer="https://elsewhere/auth/v1"),
        token_factory(SUBJECT, audience="anon", role="anon"),
    ):
        with pytest.raises(AuthError) as caught:
            verifier.verify(bad)
        messages.add(str(caught.value))
    assert messages == {"token rejected"}


# ------------------------------------------------- the one RLS bypass, pinned

def test_only_the_media_route_runs_without_the_callers_identity():
    """`as_service` is the single place the API talks to Postgres unfiltered.

    Every other query goes through `as_identity`, which drops to the
    `authenticated` role so `0002_rls.sql` decides. `as_service` does not, and
    it is safe only in the one place it is used: the media route, which
    authenticates with a ticket rather than a token and therefore has no
    identity to become. The ticket was issued through a route that did run
    under the caller's RLS, so the ownership question was already answered.

    Asserted structurally because a second call site would not fail any test.
    It would simply work, and quietly return rows the caller may not see.
    """
    import pathlib

    root = pathlib.Path(__file__).resolve().parent.parent / "src" / "api"
    call_sites = [
        path.name
        for path in root.rglob("*.py")
        # The definition itself lives in db.py; count only calls.
        if path.name != "db.py" and "as_service()" in path.read_text(encoding="utf-8")
    ]
    # The file rather than the line, so ordinary edits do not fail this while a
    # new bypass anywhere still does.
    assert call_sites == ["videos.py"], (
        f"expected the media route to be the only RLS bypass, found {call_sites}"
    )


def test_the_role_switch_allows_no_privileged_role():
    """`set role` cannot be parameterised, so the value is interpolated.

    An allowlist is what stops that being a way to ask for `service_role`,
    which has BYPASSRLS and would make every policy decorative.
    """
    from src.api.db import ALLOWED_ROLES, _apply_identity

    assert ALLOWED_ROLES == frozenset({"anon", "authenticated"})
    assert "service_role" not in ALLOWED_ROLES
    assert "postgres" not in ALLOWED_ROLES

    class _Cur:
        def execute(self, *args):
            raise AssertionError("must refuse before executing anything")

    for role in ("service_role", "postgres", "authenticated; drop table labels"):
        with pytest.raises(ValueError):
            _apply_identity(_Cur(), role, "{}")
