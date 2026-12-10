from datetime import date, datetime, timezone

from daily_reports.domain.models import FragmentSource
from daily_reports.domain.services import reglaments, reports

T1 = datetime(2026, 1, 5, 15, 0, tzinfo=timezone.utc)
T2 = datetime(2026, 1, 5, 16, 0, tzinfo=timezone.utc)
DAY = date(2026, 1, 5)


async def test_add_fragment_get_or_create(session, make_employee):
    employee = await make_employee()
    report1, fragment1 = await reports.add_fragment(
        session, employee.id, DAY, FragmentSource.text, "first", T1
    )
    report2, fragment2 = await reports.add_fragment(
        session, employee.id, DAY, FragmentSource.voice, "second", T2
    )
    assert report1.id == report2.id
    assert fragment1.id != fragment2.id
    assert report1.created_at == T1
    assert report1.updated_at == T2
    assert fragment1.created_at == T1
    assert report1.submitted is False


async def test_get_day_report_loads_fragments_and_checks(session, make_employee):
    employee = await make_employee()
    employee_id = employee.id
    reglament = await reglaments.create(session, "A", "d", "p")
    report, fragment = await reports.add_fragment(
        session, employee_id, DAY, FragmentSource.text, "first", T1
    )
    await reports.save_check(session, report, fragment, reglament.id, False, "too short", None)
    await session.commit()
    session.expire_all()
    loaded = await reports.get_day_report(session, employee_id, DAY)
    assert [f.text for f in loaded.fragments] == ["first"]
    assert [c.reason for c in loaded.fragments[0].checks] == ["too short"]
    assert await reports.get_day_report(session, employee_id, date(2026, 1, 6)) is None


async def test_save_check_rejected_and_accepted(session, make_employee):
    employee = await make_employee()
    reglament = await reglaments.create(session, "A", "d", "p")
    report, fragment = await reports.add_fragment(
        session, employee.id, DAY, FragmentSource.text, "first", T1
    )
    check = await reports.save_check(
        session, report, fragment, reglament.id, False, "no", "ignored"
    )
    assert check.id is not None
    assert report.submitted is False
    assert report.content is None

    check = await reports.save_check(session, report, fragment, reglament.id, True, "ok", "final")
    assert check.accepted is True
    assert report.submitted is True
    assert report.content == "final"


async def test_get_reports_range(session, make_employee):
    employee = await make_employee()
    for day in (date(2026, 1, 4), date(2026, 1, 5), date(2026, 1, 6), date(2026, 1, 7)):
        await reports.add_fragment(session, employee.id, day, FragmentSource.text, "x", T1)
    result = await reports.get_reports(session, date(2026, 1, 5), date(2026, 1, 6))
    assert sorted(r.date for r in result) == [date(2026, 1, 5), date(2026, 1, 6)]
