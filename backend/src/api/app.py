"""The FastAPI application.

Phase 3 builds the labeling surface and nothing else. Spec section 9 lists
eleven dashboard routes and this app serves the parts of section 7 that
`/dashboard/label` needs: label sets, labels, freezing, and the videos and media
behind them. The analytics, evidence and jobs surfaces are Phase 5, and CLAUDE.md
is explicit that creating an app for labeling is not permission to build them.

`/matches/{id}/analytics` is the route hard rule 1 is really about, and it is
deliberately absent rather than stubbed. A stub returning an empty analytics
object is a shape a frontend can start rendering against, and by the time the
numbers arrive the gating is somebody else's problem.

Run it with:

    uvicorn src.api.app:app --reload --port 8000
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api import db as api_db
from src.api.routes import evidence, label_sets, matches, videos

# The Next.js dev server. Credentials are not used across origins: the frontend
# sends a bearer token it holds itself, so there is no cookie for a third party
# site to have replayed on the user's behalf.
DEFAULT_ORIGINS = ("http://localhost:3000", "http://127.0.0.1:3000")


def allowed_origins() -> list[str]:
    configured = os.environ.get("API_ALLOWED_ORIGINS")
    if configured:
        return [origin.strip() for origin in configured.split(",") if origin.strip()]
    return list(DEFAULT_ORIGINS)


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    # The pool holds real sockets against the session pooler. Leaving them for
    # the process exit works, and closing them means a reload during development
    # does not accumulate connections against a project that has a limit.
    api_db.close_pool()


def create_app() -> FastAPI:
    app = FastAPI(
        title="tt-platform",
        description=(
            "Table tennis broadcast analysis. This build serves the Phase 3 "
            "labeling surface only."
        ),
        version="0.3.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins(),
        allow_credentials=False,
        # Every method a route here serves, and no more. DELETE was missing
        # until 2026-08-13, which made `DELETE /label-sets/{id}/labels/{id}`
        # unreachable from a browser while pytest, which calls the app directly
        # and sends no preflight, went on passing. Both undo and the per-mark
        # delete failed in the tool with a generic message, because a blocked
        # preflight makes `fetch` reject rather than return a response.
        #
        # Not a wildcard: there is no update route, deliberately, and the
        # schema's immutability triggers are written on that basis.
        allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Range"],
        # Without this a cross origin <video> cannot read Content-Range, and
        # seeking silently stops working.
        expose_headers=["Content-Range", "Accept-Ranges", "Content-Length"],
    )

    @app.get("/health", tags=["meta"])
    def health() -> dict:
        """Liveness only. Deliberately says nothing about the database.

        A health check that reports on a dependency invites being read as a
        status page, and this one is called by a dev server loop.
        """
        return {"status": "ok", "surface": "phase 3 labeling"}

    app.include_router(label_sets.router)
    app.include_router(videos.router)
    app.include_router(evidence.router)
    app.include_router(matches.router)
    return app


app = create_app()
