from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from daily_reports.domain.clock import is_weekend, local_date
from daily_reports.domain.models import Check, Employee, Fragment, Pause, Report
from daily_reports.domain.services import employees, pauses, reports


class DayStatus(StrEnum):
    submitted = "submitted"
    not_submitted = "not_submitted"
    paused = "paused"
    weekend = "weekend"


@dataclass
class EmployeeDays:
    employee: Employee
    days: dict[date, DayStatus | None]


@dataclass
class EmployeeDay:
    employee: Employee
    status: DayStatus | None
    report: Report | None


@dataclass
class Summary:
    submitted: list[Employee]
    not_submitted: list[Employee]
    paused: list[Employee]
    fragments: dict[int, int]
    accepted_at: dict[int, datetime]


def _cell(
    employee: Employee,
    day: date,
    now: datetime,
    submitted_days: set[date],
    employee_pauses: list[Pause],
) -> DayStatus | None:
    if day > local_date(now):
        return None
    if employee.activated_at and day < local_date(employee.activated_at):
        return None
    if day in submitted_days:
        return DayStatus.submitted
    if any(p.date_from <= day <= p.date_to for p in employee_pauses):
        return DayStatus.paused
    if is_weekend(day):
        return DayStatus.weekend
    return DayStatus.not_submitted


async def _load_cells(
    session: AsyncSession, date_from: date, date_to: date, now: datetime
) -> list[tuple[Employee, dict[date, DayStatus | None], dict[date, Report]]]:
    active = await employees.list_active(session)
    day_reports = await reports.get_reports(session, date_from, date_to)
    approved = await pauses.approved_in_range(session, date_from, date_to)
    days = [date_from + timedelta(days=i) for i in range((date_to - date_from).days + 1)]
    rows = []
    for employee in active:
        own_reports = {r.date: r for r in day_reports if r.employee_id == employee.id}
        submitted_days = {d for d, r in own_reports.items() if r.submitted}
        own_pauses = [p for p in approved if p.employee_id == employee.id]
        cells = {d: _cell(employee, d, now, submitted_days, own_pauses) for d in days}
        rows.append((employee, cells, own_reports))
    return rows


async def get_statuses(
    session: AsyncSession, date_from: date, date_to: date, now: datetime
) -> list[EmployeeDays]:
    rows = await _load_cells(session, date_from, date_to, now)
    return [EmployeeDays(employee=e, days=cells) for e, cells, _ in rows]


async def get_day(session: AsyncSession, day: date, now: datetime) -> list[EmployeeDay]:
    rows = await _load_cells(session, day, day, now)
    result = []
    for employee, cells, own_reports in rows:
        report = (
            await reports.get_day_report(session, employee.id, day) if day in own_reports else None
        )
        result.append(EmployeeDay(employee=employee, status=cells[day], report=report))
    return result


async def get_employee_day(
    session: AsyncSession, employee_id: int, day: date, now: datetime
) -> EmployeeDay | None:
    for item in await get_day(session, day, now):
        if item.employee.id == employee_id:
            return item
    return None


async def _split(session: AsyncSession, day: date) -> tuple[list[Employee], set[int], set[int]]:
    active = await employees.list_active(session)
    submitted = {r.employee_id for r in await reports.get_reports(session, day, day) if r.submitted}
    paused = {p.employee_id for p in await pauses.approved_in_range(session, day, day)}
    return active, submitted, paused


async def get_summary(session: AsyncSession, day: date) -> Summary:
    active, submitted, paused = await _split(session, day)
    counts = await session.execute(
        select(Report.employee_id, func.count(Fragment.id))
        .join(Fragment, Fragment.report_id == Report.id)
        .where(Report.date == day)
        .group_by(Report.employee_id)
    )
    accepted = await session.execute(
        select(Report.employee_id, func.min(Fragment.created_at))
        .join(Fragment, Fragment.report_id == Report.id)
        .join(Check, Check.fragment_id == Fragment.id)
        .where(Report.date == day, Check.accepted)
        .group_by(Report.employee_id)
    )
    return Summary(
        submitted=[e for e in active if e.id in submitted],
        paused=[e for e in active if e.id not in submitted and e.id in paused],
        not_submitted=[e for e in active if e.id not in submitted and e.id not in paused],
        fragments=dict(counts.all()),
        accepted_at=dict(accepted.all()),
    )


async def get_to_remind(session: AsyncSession, day: date) -> list[Employee]:
    active, submitted, paused = await _split(session, day)
    return [e for e in active if e.id not in submitted and e.id not in paused]
