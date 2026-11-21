"""The time a machine is moved by is the time that passed, not the length of the interval."""

from __future__ import annotations

from ziomek.scheduler.elapsed import time_to_move


def test_the_time_a_machine_is_moved_by_is_the_time_that_passed():
    """A run that comes half a second after the one before moves a machine by half a second."""
    assert time_to_move(1000.0, 1000.5) == 0.5, "the machine was moved by the interval, not by the time that passed"


def test_time_that_was_already_moved_is_not_moved_again():
    """A run at the same moment as the one before moves nothing, so a pause is not counted twice."""
    assert time_to_move(1000.5, 1000.5) == 0, "time that was already moved was moved again"


def test_a_machine_new_to_the_run_is_not_moved_because_no_time_has_passed_yet():
    """The first run after a machine is put in the run has nothing behind it, so it moves nothing."""
    assert time_to_move(None, 1000.0) == 0, "a machine was moved by time that had not passed"
