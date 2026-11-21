"""The time a machine is moved by is the time that passed between two runs."""

from __future__ import annotations


def time_to_move(last_moved: float | None, now: float) -> float:
    """Answer the time between the moment a machine was last moved and this run.

    A machine new to the run has nothing behind it, so it is not moved by time that had not
    passed yet.
    """
    if last_moved is None:
        return 0.0
    return now - last_moved
