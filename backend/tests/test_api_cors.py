"""The CORS preflight, per method. Test priority 11.

These exist because of a defect that every other test in this suite was
structurally unable to see. `TestClient` calls the app directly, so a route is
reachable from pytest whether or not a browser would be allowed to call it, and
`DELETE /label-sets/{id}/labels/{id}` was covered by passing tests while being
impossible to invoke from the labeling tool: `allow_methods` listed GET, POST
and OPTIONS, so the browser's preflight for DELETE was answered without DELETE
in it and the request never left the page.

The symptom is worth recording because it is misleading. A blocked preflight
makes `fetch` reject with a TypeError rather than return a response, so the
frontend's `ApiError` branch never runs and the labeler is shown the generic
"could not remove the label" instead of anything naming CORS. Undo appeared
broken, the per-mark delete appeared broken, and the route was fine.

So these assert the preflight rather than the route: what is being checked is
that a browser is permitted to make the call, which is a different question from
whether the call works once made.
"""

from __future__ import annotations

import pytest

pytest.importorskip("fastapi")

from fastapi.testclient import TestClient  # noqa: E402

from src.api.app import DEFAULT_ORIGINS, create_app  # noqa: E402

ORIGIN = DEFAULT_ORIGINS[0]


@pytest.fixture
def client():
    with TestClient(create_app()) as test_client:
        yield test_client


def preflight(client: TestClient, path: str, method: str):
    return client.options(
        path,
        headers={
            "Origin": ORIGIN,
            "Access-Control-Request-Method": method,
            "Access-Control-Request-Headers": "authorization,content-type",
        },
    )


# Every method the labeling tool actually issues. DELETE is the one that was
# missing; the others are here so that a future edit narrowing the list fails
# for whichever method it breaks rather than silently for one of them.
@pytest.mark.parametrize(
    "method, path",
    [
        ("GET", "/videos"),
        ("GET", "/label-sets"),
        ("POST", "/label-sets"),
        ("POST", "/videos/00000000-0000-0000-0000-000000000000/media-ticket"),
        (
            "DELETE",
            "/label-sets/00000000-0000-0000-0000-000000000000/labels/"
            "00000000-0000-0000-0000-000000000000",
        ),
    ],
)
def test_the_browser_is_allowed_to_call_every_method_the_tool_uses(
    client, method, path
):
    response = preflight(client, path, method)

    assert response.status_code == 200, (
        f"the preflight for {method} {path} was refused, so a browser never "
        f"sends the request at all"
    )
    allowed = response.headers.get("access-control-allow-methods", "")
    assert method in [item.strip() for item in allowed.split(",")], (
        f"{method} is not in Access-Control-Allow-Methods ({allowed!r}), so the "
        f"browser blocks it before it reaches the route"
    )
    assert response.headers.get("access-control-allow-origin") == ORIGIN


def test_a_method_the_tool_does_not_use_is_still_refused():
    """The allowance is a list, not a wildcard, and this is what says so.

    Without this the fix for DELETE could have been `allow_methods=["*"]`, which
    would pass every case above while granting PUT and PATCH that nothing here
    serves. Routes are append-and-delete by design: `append_label`'s docstring
    says there is no update, and the schema's immutability triggers are written
    on that basis.
    """
    with TestClient(create_app()) as client:
        response = preflight(client, "/label-sets", "PATCH")
        allowed = response.headers.get("access-control-allow-methods", "")
        assert "PATCH" not in [item.strip() for item in allowed.split(",")]
        assert "*" not in allowed


def test_range_survives_the_preflight_for_media():
    """A seeking `<video>` sends Range, and a header not allowed is a blocked seek.

    Not a new check so much as the other half of the one above: the media route
    is a GET, so its method was never the problem, and the header is what makes
    the range request rather than a whole file download.
    """
    with TestClient(create_app()) as client:
        response = client.options(
            "/videos/00000000-0000-0000-0000-000000000000/media",
            headers={
                "Origin": ORIGIN,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "range",
            },
        )
        assert response.status_code == 200
        allowed = response.headers.get("access-control-allow-headers", "").lower()
        assert "range" in allowed
