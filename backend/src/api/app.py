"""The FastAPI application.

Serves every surface spec section 9 asks for, as of Phase 5 on 2026-08-14:
labeling, evidence, matches and their analytics and trajectories, the job queue
and players.

**`/matches/{id}/analytics` is the route hard rule 1 is really about.** It was
deliberately absent rather than stubbed through Phase 3, because a stub returning
an empty analytics object is a shape a frontend can start rendering against and
by the time the numbers arrive the gating is somebody else's problem. It now
exists and returns the gated shapes for real: three of the four claims it carries
come back gated, because bounce placement and stroke side have no labels.

**One route is still absent rather than stubbed**, on the same reasoning:
`POST /videos/{id}/jobs`, which section 7 specifies for enqueueing. A route that
accepts a job and drops it is worse than no route.

Run it with:

    uvicorn src.api.app:app --reload --port 8000
"""

from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.api import db as api_db
from src.api.routes import evidence, jobs, label_sets, matches, videos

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
            "Table tennis broadcast analysis. Every rate returned here either "
            "carries a denominator and an interval or comes back gated."
        ),
        version="0.5.0",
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
        return {"status": "ok", "surface": "phase 5 dashboard"}

    app.include_router(label_sets.router)
    app.include_router(videos.router)
    app.include_router(evidence.router)
    app.include_router(matches.router)
    app.include_router(jobs.router)
    return app


app = create_app()
