from datetime import date

import pytest

from daily_reports.domain.models import PauseReason, PauseStatus
from daily_reports.domain.services import pauses


async def test_request_creates_pending(session, make_employee):
    employee = await make_employee()
    pause = await pauses.request(
        session, employee.id, date(2026, 1, 5), date(2026, 1, 7), PauseReason.vacation, None
    )
    assert pause.status == PauseStatus.pending
    assert pause.id is not None


async def test_request_single_day_allowed(session, make_employee):
    employee = await make_employee()
    await pauses.request(
        session, employee.id, date(2026, 1, 5), date(2026, 1, 5), PauseReason.sick_leave, None
    )


async def test_request_reversed_dates(session, make_employee):
    employee = await make_employee()
    with pytest.raises(ValueError):
        await pauses.request(
            session, employee.id, date(2026, 1, 7), date(2026, 1, 5), PauseReason.vacation, None
        )


@pytest.mark.parametrize("comment", [None, "", "   "])
async def test_request_other_needs_comment(session, make_employee, comment):
    employee = await make_employee()
    with pytest.raises(ValueError):
        await pauses.request(
            session, employee.id, date(2026, 1, 5), date(2026, 1, 6), PauseReason.other, comment
        )


async def test_request_other_with_comment(session, make_employee):
    employee = await make_employee()
    pause = await pauses.request(
        session, employee.id, date(2026, 1, 5), date(2026, 1, 6), PauseReason.other, "moving"
    )
    assert pause.reason_comment == "moving"


@pytest.mark.parametrize(
    "approve,expected", [(True, PauseStatus.approved), (False, PauseStatus.rejected)]
)
async def test_decide(session, make_employee, approve, expected):
    employee = await make_employee()
    pause = await pauses.request(
        session, employee.id, date(2026, 1, 5), date(2026, 1, 6), PauseReason.vacation, None
    )
    decided = await pauses.decide(session, pause.id, approve)
    assert decided.status == expected
    assert decided.employee.id == employee.id
    assert decided.employee.chat is not None
    assert await pauses.decide(session, pause.id, True) is None


async def test_decide_missing(session):
    assert await pauses.decide(session, 999, True) is None


async def test_approved_in_range_overlap(session, make_employee):
    employee = await make_employee()

    async def approved(date_from, date_to, approve=True):
        pause = await pauses.request(
            session, employee.id, date_from, date_to, PauseReason.vacation, None
        )
        await pauses.decide(session, pause.id, approve)
        return pause.id

    before = await approved(date(2026, 1, 1), date(2026, 1, 9))
    touching_start = await approved(date(2026, 1, 1), date(2026, 1, 10))
    inside = await approved(date(2026, 1, 12), date(2026, 1, 13))
    touching_end = await approved(date(2026, 1, 20), date(2026, 1, 25))
    after = await approved(date(2026, 1, 21), date(2026, 1, 25))
    await approved(date(2026, 1, 12), date(2026, 1, 13), approve=False)
    await pauses.request(
        session, employee.id, date(2026, 1, 12), date(2026, 1, 13), PauseReason.vacation, None
    )
    result = await pauses.approved_in_range(session, date(2026, 1, 10), date(2026, 1, 20))
    assert {p.id for p in result} == {touching_start, inside, touching_end}
    assert before not in {p.id for p in result}
    assert after not in {p.id for p in result}
