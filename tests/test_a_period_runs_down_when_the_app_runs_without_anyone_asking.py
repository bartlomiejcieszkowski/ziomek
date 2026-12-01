"""A period a call asked for runs down at a run, because the run is what moves a machine."""

from __future__ import annotations

import pytest

from ziomek import roster
from ziomek.scheduler import clear, run


@pytest.fixture(autouse=True)
def no_machine_is_kept_between_tests():
    """A test builds its own machines, so a run must not move machines another test put in."""
    clear()
    yield
    clear()


def test_a_period_named_for_a_participant_is_not_ended_by_a_run_that_moved_no_time():
    """A run that has no time behind it moves nothing, so a period keeps all of its time."""
    reports: list[dict] = []
    running_roster = roster.Roster(changed=reports.append)
    participant = running_roster.join("Ala")
    reports.clear()  # the join is not the change this test is about
    participant.state_machine.setExpression("dying", duration_ms=400)
    reports.clear()  # the request is not the change this test is about
    run(1000.0)
    assert reports == [], "a period was ended by a run that had moved no time"


def test_a_period_named_for_a_participant_ends_at_the_run_after_its_time_has_passed():
    """The end of a period is only seen when a machine is moved, so a run is what ends it."""
    reports: list[dict] = []
    running_roster = roster.Roster(changed=reports.append)
    participant = running_roster.join("Ala")
    reports.clear()  # the join is not the change this test is about
    participant.state_machine.setExpression("dying", duration_ms=400)
    reports.clear()  # the request is not the change this test is about
    run(1000.0)
    run(1000.5)
    assert len(reports) == 1, "the period did not end at the run after its time had passed"


def test_a_run_moves_every_machine_it_was_asked_to_move():
    """A run that moves only the first machine it was asked to move leaves the other period running."""
    reports: list[dict] = []
    running_roster = roster.Roster(changed=reports.append)
    first = running_roster.join("Ala")
    second = running_roster.join("Aldona")
    reports.clear()  # the joins are not the changes this test is about
    first.state_machine.setExpression("dying", duration_ms=400)
    second.state_machine.setExpression("happy", duration_ms=400)
    reports.clear()  # the requests are not the changes this test is about
    run(1000.0)
    run(1000.5)
    assert len(reports) == 2, "a machine the run was asked to move was not moved"


def test_a_participant_that_left_is_not_moved_anymore():
    """A machine kept after its participant is gone is still moved, so a change is reported for someone gone."""
    reports: list[dict] = []
    running_roster = roster.Roster(changed=reports.append)
    participant = running_roster.join("Ala")
    participant.state_machine.setExpression("dying", duration_ms=400)
    participant.leave()
    reports.clear()  # the leave is not the change this test is about
    run(1000.0)
    run(1000.5)
    assert reports == [], "a machine of a participant that left was moved"


def test_a_period_named_for_a_participant_ends_while_the_app_only_runs_by_itself():
    """Nothing is asked of the app for a period to end, so the run it keeps ends it by itself."""
    import asyncio

    from ziomek.scheduler import keep_moving

    reports: list[dict] = []
    running_roster = roster.Roster(changed=reports.append)
    participant = running_roster.join("Ala")
    participant.state_machine.setExpression("dying", duration_ms=40)
    reports.clear()  # the request is not the change this test is about

    async def run_the_app_for_a_moment():
        task = asyncio.create_task(keep_moving(0.01))
        await asyncio.sleep(0.2)
        task.cancel()

    asyncio.run(run_the_app_for_a_moment())

    assert len(reports) == 1, "the period did not end while the app ran by itself"
