from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from daily_reports.domain.models import Employee, Pause, PauseReason, PauseStatus


async def request(
    session: AsyncSession,
    employee_id: int,
    date_from: date,
    date_to: date,
    reason: PauseReason,
    reason_comment: str | None,
) -> Pause:
    if date_from > date_to:
        raise ValueError("date_from must not be after date_to")
    if reason == PauseReason.other and not (reason_comment and reason_comment.strip()):
        raise ValueError("comment is required for reason 'other'")
    pause = Pause(
        employee_id=employee_id,
        date_from=date_from,
        date_to=date_to,
        reason=reason,
        reason_comment=reason_comment,
        status=PauseStatus.pending,
    )
    session.add(pause)
    await session.flush()
    return pause


async def decide(session: AsyncSession, pause_id: int, approve: bool) -> Pause | None:
    pause = await session.scalar(
        select(Pause)
        .where(Pause.id == pause_id)
        .options(selectinload(Pause.employee).selectinload(Employee.chat))
    )
    if pause is None or pause.status != PauseStatus.pending:
        return None
    pause.status = PauseStatus.approved if approve else PauseStatus.rejected
    await session.flush()
    return pause


async def approved_in_range(session: AsyncSession, date_from: date, date_to: date) -> list[Pause]:
    result = await session.scalars(
        select(Pause).where(
            Pause.status == PauseStatus.approved,
            Pause.date_from <= date_to,
            Pause.date_to >= date_from,
        )
    )
    return list(result)
