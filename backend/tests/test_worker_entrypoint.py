"""The worker's documented command, executed rather than imported.

**This project has shipped a worker that registers no handlers twice.** Phase 1:
`runner.py` never imported `handlers`, so the decorators never ran. 2026-08-15:
the import was there, but `handlers.py` reached the registry with
`from src.worker.runner import register` while the runner was running as
`__main__`, so Python built a second copy of the module and the registrations
landed in a `HANDLERS` that `run_one` never reads. Both times every claimed job
failed with "no handler registered for job kind 'detect'". The second time it
burned fifteen queued jobs before anyone looked.

**Both times the whole unit suite was green**, because a test that does
`from src.worker import handlers` imports the runner under its real name and
never reproduces the `__main__` aliasing at all. The only test that can see this
is one that runs the command the documentation tells a person to run, which is
what this file does.

`--check` exists for this: it prints the registry and exits, so the assertion is
about the real entry point rather than about a stand in.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]

# Every kind the queue can carry, per the `jobs.kind` check constraint minus the
# two Phase 5 left as interfaces.
EXPECTED = ("bounce", "detect", "pose", "rally", "uplift")


def run_entrypoint(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-m", "src.worker.runner", *args],
        cwd=BACKEND,
        capture_output=True,
        text=True,
        timeout=300,
    )


def test_the_documented_command_registers_its_handlers():
    """`python -m src.worker.runner` is what SETUP-GUIDE tells a person to run."""
    result = run_entrypoint("--check")

    assert result.returncode == 0, result.stderr
    for kind in EXPECTED:
        assert kind in result.stdout, (
            f"{kind!r} missing from {result.stdout!r}. A worker starting without "
            "it fails every job of that kind it claims."
        )


def test_it_refuses_to_start_with_an_empty_registry():
    """The failure mode is loud now rather than printed and ignored.

    Both incidents announced `handlers=[]` on the startup line and then went on
    to claim jobs anyway. Exiting non zero is the difference between a worker
    that is obviously broken and one that quietly destroys a queue.
    """
    source = (BACKEND / "src" / "worker" / "runner.py").read_text(encoding="utf-8")
    assert "if not HANDLERS:" in source
    assert "return 1" in source.split("if not HANDLERS:")[1][:400]


def test_the_registry_is_not_defined_in_the_entry_point_module():
    """The structural guard, so the aliasing cannot come back.

    `HANDLERS` must live somewhere that is never `__main__`. If a future change
    moves it back into `runner.py`, the two module objects reappear and every
    handler registration goes to the wrong dict again.
    """
    runner = (BACKEND / "src" / "worker" / "runner.py").read_text(encoding="utf-8")
    handlers = (BACKEND / "src" / "worker" / "handlers.py").read_text(encoding="utf-8")

    assert "HANDLERS: dict[str, Handler] = {}" not in runner, (
        "the registry is defined in the entry point module again"
    )
    assert "from src.worker.registry import" in runner
    assert "from src.worker.runner import register" not in handlers, (
        "handlers reaches the registry through the entry point module again"
    )
