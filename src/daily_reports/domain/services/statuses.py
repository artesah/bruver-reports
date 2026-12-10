from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy.ext.asyncio import AsyncSession

from daily_reports.domain.models import Employee, Report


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


async def get_statuses(
    session: AsyncSession, date_from: date, date_to: date, now: datetime
) -> list[EmployeeDays]:
    raise NotImplementedError


async def get_day(session: AsyncSession, day: date, now: datetime) -> list[EmployeeDay]:
    raise NotImplementedError


async def get_employee_day(
    session: AsyncSession, employee_id: int, day: date, now: datetime
) -> EmployeeDay | None:
    raise NotImplementedError


async def get_summary(session: AsyncSession, day: date) -> Summary:
    raise NotImplementedError


async def get_to_remind(session: AsyncSession, day: date) -> list[Employee]:
    raise NotImplementedError
