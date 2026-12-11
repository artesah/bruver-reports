from datetime import date, datetime, timezone

from daily_reports.domain.models import EmployeeStatus, FragmentSource, PauseReason
from daily_reports.domain.services import pauses, reports, statuses
from daily_reports.domain.services.statuses import DayStatus

NOW = datetime(2026, 1, 8, 12, 0, tzinfo=timezone.utc)
CREATED = datetime(2026, 1, 2, 12, 0, tzinfo=timezone.utc)
FRIDAY = date(2026, 1, 2)
SATURDAY = date(2026, 1, 3)
MONDAY = date(2026, 1, 5)
TUESDAY = date(2026, 1, 6)
WEDNESDAY = date(2026, 1, 7)
THURSDAY = date(2026, 1, 8)


async def employee_activated(make_employee, session, **kwargs):
    employee = await make_employee(**kwargs)
    employee.activated_at = CREATED
    await session.commit()
    return employee


async def submit(session, employee, day):
    report, _ = await reports.add_fragment(session, employee.id, day, FragmentSource.text, "x", NOW)
    report.submitted = True
    await session.flush()


async def approve_pause(session, employee, date_from, date_to):
    pause = await pauses.request(
        session, employee.id, date_from, date_to, PauseReason.vacation, None
    )
    await pauses.decide(session, pause.id, True)


async def test_matrix(session, make_employee):
    employee = await employee_activated(make_employee, session)
    await submit(session, employee, MONDAY)
    await approve_pause(session, employee, MONDAY, TUESDAY)
    await approve_pause(session, employee, SATURDAY, SATURDAY)
    rows = await statuses.get_statuses(session, date(2026, 1, 1), date(2026, 1, 9), NOW)
    assert len(rows) == 1
    days = rows[0].days
    assert list(days) == [date(2026, 1, d) for d in range(1, 10)]
    assert days[date(2026, 1, 1)] is None
    assert days[FRIDAY] == DayStatus.not_submitted
    assert days[SATURDAY] == DayStatus.paused
    assert days[date(2026, 1, 4)] == DayStatus.weekend
    assert days[MONDAY] == DayStatus.submitted
    assert days[TUESDAY] == DayStatus.paused
    assert days[WEDNESDAY] == DayStatus.not_submitted
    assert days[THURSDAY] == DayStatus.not_submitted
    assert days[date(2026, 1, 9)] is None


async def test_submitted_beats_weekend(session, make_employee):
    employee = await employee_activated(make_employee, session)
    await submit(session, employee, SATURDAY)
    rows = await statuses.get_statuses(session, SATURDAY, SATURDAY, NOW)
    assert rows[0].days[SATURDAY] == DayStatus.submitted


async def test_unsubmitted_report_is_not_submitted(session, make_employee):
    employee = await employee_activated(make_employee, session)
    await reports.add_fragment(session, employee.id, MONDAY, FragmentSource.text, "x", NOW)
    rows = await statuses.get_statuses(session, MONDAY, MONDAY, NOW)
    assert rows[0].days[MONDAY] == DayStatus.not_submitted


async def test_pending_pause_ignored(session, make_employee):
    employee = await employee_activated(make_employee, session)
    await pauses.request(session, employee.id, MONDAY, MONDAY, PauseReason.vacation, None)
    rows = await statuses.get_statuses(session, MONDAY, MONDAY, NOW)
    assert rows[0].days[MONDAY] == DayStatus.not_submitted


async def test_activated_at_uses_local_date(session, make_employee):
    employee = await make_employee()
    employee.activated_at = datetime(2026, 1, 5, 23, 30, tzinfo=timezone.utc)
    await session.commit()
    rows = await statuses.get_statuses(session, MONDAY, TUESDAY, NOW)
    assert rows[0].days[MONDAY] is None
    assert rows[0].days[TUESDAY] == DayStatus.not_submitted


async def test_created_at_does_not_limit_days(session, make_employee):
    employee = await make_employee()
    employee.created_at = datetime(2026, 1, 7, 12, 0, tzinfo=timezone.utc)
    await session.commit()
    rows = await statuses.get_statuses(session, MONDAY, TUESDAY, NOW)
    assert rows[0].days[MONDAY] == DayStatus.not_submitted


async def test_only_active_ordered(session, make_employee):
    await employee_activated(make_employee, session, name="Zed")
    await employee_activated(make_employee, session, name="Anna")
    await employee_activated(make_employee, session, name="B", status=EmployeeStatus.blocked)
    await employee_activated(make_employee, session, name="P", status=EmployeeStatus.pending)
    rows = await statuses.get_statuses(session, MONDAY, MONDAY, NOW)
    assert [r.employee.name for r in rows] == ["Anna", "Zed"]
    assert all(r.employee.chat is not None for r in rows)


async def test_get_day(session, make_employee):
    done = await employee_activated(make_employee, session, name="A")
    await employee_activated(make_employee, session, name="B")
    await submit(session, done, MONDAY)
    await session.commit()
    session.expire_all()
    items = await statuses.get_day(session, MONDAY, NOW)
    assert [i.employee.name for i in items] == ["A", "B"]
    assert items[0].status == DayStatus.submitted
    assert [f.text for f in items[0].report.fragments] == ["x"]
    assert items[0].report.fragments[0].checks == []
    assert items[1].status == DayStatus.not_submitted
    assert items[1].report is None


async def test_get_employee_day(session, make_employee):
    employee = await employee_activated(make_employee, session)
    blocked = await employee_activated(make_employee, session, status=EmployeeStatus.blocked)
    item = await statuses.get_employee_day(session, employee.id, MONDAY, NOW)
    assert item.employee.id == employee.id
    assert item.status == DayStatus.not_submitted
    assert item.report is None
    assert await statuses.get_employee_day(session, blocked.id, MONDAY, NOW) is None
    assert await statuses.get_employee_day(session, 9999, MONDAY, NOW) is None


async def test_summary_and_to_remind(session, make_employee):
    done = await employee_activated(make_employee, session, name="Done")
    paused = await employee_activated(make_employee, session, name="Paused")
    both = await employee_activated(make_employee, session, name="Both")
    missing = await employee_activated(make_employee, session, name="Missing")
    await employee_activated(make_employee, session, name="Blocked", status=EmployeeStatus.blocked)
    await submit(session, done, MONDAY)
    await submit(session, both, MONDAY)
    await approve_pause(session, paused, MONDAY, MONDAY)
    await approve_pause(session, both, MONDAY, MONDAY)
    await reports.add_fragment(session, missing.id, MONDAY, FragmentSource.text, "x", NOW)
    summary = await statuses.get_summary(session, MONDAY)
    assert [e.name for e in summary.submitted] == ["Both", "Done"]
    assert [e.name for e in summary.paused] == ["Paused"]
    assert [e.name for e in summary.not_submitted] == ["Missing"]
    to_remind = await statuses.get_to_remind(session, MONDAY)
    assert [e.name for e in to_remind] == ["Missing"]
    assert to_remind[0].chat is not None
