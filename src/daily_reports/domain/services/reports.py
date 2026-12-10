from datetime import date, datetime

from sqlalchemy.ext.asyncio import AsyncSession

from daily_reports.domain.models import Check, Fragment, FragmentSource, Report


async def get_day_report(session: AsyncSession, employee_id: int, day: date) -> Report | None:
    raise NotImplementedError


async def get_reports(session: AsyncSession, date_from: date, date_to: date) -> list[Report]:
    raise NotImplementedError


async def add_fragment(
    session: AsyncSession,
    employee_id: int,
    day: date,
    source: FragmentSource,
    text: str,
    received_at: datetime,
) -> tuple[Report, Fragment]:
    raise NotImplementedError


async def save_check(
    session: AsyncSession,
    report: Report,
    fragment: Fragment,
    reglament_id: int,
    accepted: bool,
    reason: str,
    content: str | None,
) -> Check:
    raise NotImplementedError
