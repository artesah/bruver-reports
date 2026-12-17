from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from daily_reports.domain.models import Check, Fragment, FragmentSource, Report


async def get_day_report(session: AsyncSession, employee_id: int, day: date) -> Report | None:
    return await session.scalar(
        select(Report)
        .where(Report.employee_id == employee_id, Report.date == day)
        .options(selectinload(Report.fragments).selectinload(Fragment.checks))
    )


async def get_reports(session: AsyncSession, date_from: date, date_to: date) -> list[Report]:
    result = await session.scalars(
        select(Report).where(Report.date >= date_from, Report.date <= date_to)
    )
    return list(result)


async def add_fragment(
    session: AsyncSession,
    employee_id: int,
    day: date,
    source: FragmentSource,
    text: str,
    received_at: datetime,
) -> tuple[Report, Fragment]:
    report = await session.scalar(
        select(Report).where(Report.employee_id == employee_id, Report.date == day)
    )
    if report is None:
        report = Report(employee_id=employee_id, date=day, created_at=received_at)
        session.add(report)
    fragment = Fragment(report=report, source=source, text=text, created_at=received_at)
    session.add(fragment)
    report.updated_at = received_at
    await session.flush()
    return report, fragment


async def save_check(
    session: AsyncSession,
    report: Report,
    fragment: Fragment,
    reglament_id: int,
    accepted: bool,
    reason: str,
    content: str | None,
) -> Check:
    check = Check(
        fragment_id=fragment.id, reglament_id=reglament_id, accepted=accepted, reason=reason
    )
    session.add(check)
    if accepted:
        report.submitted = True
        report.content = content
    await session.flush()
    return check
