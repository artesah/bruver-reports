from datetime import time

from daily_reports.domain.services import reglaments


async def test_empty(session):
    assert await reglaments.get_current(session) is None
    assert await reglaments.next_version(session) == 1


async def test_versioning_and_new_is_inactive(session):
    first = await reglaments.create(session, "A", "desc", "prompt a")
    second = await reglaments.create(
        session, "B", "desc", "prompt b", time(10, 0), time(12, 0), time(11, 0)
    )
    assert (first.version, second.version) == (1, 2)
    assert second.window_start == time(10, 0)
    assert (first.is_active, second.is_active) == (False, False)
    assert await reglaments.get_current(session) is None
    assert await reglaments.next_version(session) == 3


async def test_activate_switches_the_only_active(session):
    first = await reglaments.create(session, "A", "d", "p")
    second = await reglaments.create(session, "B", "d", "p")
    await reglaments.activate(session, second.id)
    assert (await reglaments.get_current(session)).id == second.id
    await reglaments.activate(session, first.id)
    await session.refresh(second)
    assert (await reglaments.get_current(session)).id == first.id
    assert second.is_active is False
    assert await reglaments.activate(session, 999) is None


async def test_in_window_edges(session):
    reglament = await reglaments.create(
        session, "A", "d", "p", time(16, 0), time(22, 0), time(21, 0)
    )
    assert reglaments.in_window(reglament, time(16, 0)) is True
    assert reglaments.in_window(reglament, time(15, 59, 59)) is False
    assert reglaments.in_window(reglament, time(21, 59, 59)) is True
    assert reglaments.in_window(reglament, time(22, 0)) is False
