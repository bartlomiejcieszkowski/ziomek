"""The machines the app was asked to move, and the run that moves them."""

from __future__ import annotations

import asyncio
import time
from typing import Any

from ziomek.scheduler.elapsed import time_to_move

# Which moment each machine was last moved at. A machine new to the run has no moment yet.
moved_at: dict[Any, float | None] = {}


def register(machine: Any) -> None:
    """Put a machine in the run. The part that built it is the one that knows when to stop moving it."""
    moved_at[machine] = None


def forget(machine: Any) -> None:
    """Take a machine out of the run, because the part that built it is gone."""
    moved_at.pop(machine, None)


def clear() -> None:
    """Take every machine out of the run, so a run does not move machines a test is not about."""
    moved_at.clear()


def run(now: float) -> None:
    """Move every machine the run was asked to move by the time that passed since it was moved last."""
    for machine, last_moved in moved_at.items():
        moved_at[machine] = now
        # The machine counts a run in milliseconds, so the time that passed is given in that unit.
        machine.tick(time_to_move(last_moved, now) * 1000)


async def keep_moving(interval: float) -> None:
    """Run on the event loop, spending the time that went by on every machine the run holds."""
    while True:
        await asyncio.sleep(interval)
        run(time.monotonic())
