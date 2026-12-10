from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from daily_reports.domain.models import Pause, PauseReason


async def request(
    session: AsyncSession,
    employee_id: int,
    date_from: date,
    date_to: date,
    reason: PauseReason,
    reason_comment: str | None,
) -> Pause:
    raise NotImplementedError


async def decide(session: AsyncSession, pause_id: int, approve: bool) -> Pause | None:
    raise NotImplementedError


async def approved_in_range(session: AsyncSession, date_from: date, date_to: date) -> list[Pause]:
    raise NotImplementedError
