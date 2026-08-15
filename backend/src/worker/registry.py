"""The handler registry, in a module that can never be `__main__`.

**This module exists because of a specific defect, found 2026-08-15.** The
registry used to live in `runner.py`, and `handlers.py` reached it with
`from src.worker.runner import register`. Under the documented command,
`python -m src.worker.runner`, Python runs the runner as `__main__` and then
imports it a *second* time under its real name when `handlers` asks for
`register`. Those are two distinct module objects with two distinct `HANDLERS`
dicts. The decorators populated one; `run_one` read the other, which stayed
empty, and every claimed job failed with "no handler registered for job kind
'detect'".

That is the second time this project has shipped a worker that registers nothing.
The first was in Phase 1, when `runner.py` simply never imported `handlers`, and
the fix was to add the import. The import was there this time and the failure
was identical, because the fix addressed the symptom rather than the shape.

Keeping the registry here removes the hazard rather than working around it:
`src.worker.registry` is only ever reached by its real name, so there is exactly
one `HANDLERS` no matter how the worker is started.

`tests/test_worker_entrypoint.py` runs the real command in a subprocess and
asserts the handlers are there, because every unit test that imports the runner
normally passed throughout both incidents.
"""

from __future__ import annotations

from typing import Callable, Optional

# kind -> handler. A handler takes the job row and returns a dict merged into
# the job's recorded result, or raises.
Handler = Callable[[dict], Optional[dict]]
HANDLERS: dict[str, Handler] = {}


def register(kind: str) -> Callable[[Handler], Handler]:
    def decorator(fn: Handler) -> Handler:
        HANDLERS[kind] = fn
        return fn

    return decorator
