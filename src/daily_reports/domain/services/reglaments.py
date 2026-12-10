from datetime import time

from sqlalchemy.ext.asyncio import AsyncSession

from daily_reports.domain.models import Reglament


async def get_current(session: AsyncSession) -> Reglament | None:
    raise NotImplementedError


async def create(
    session: AsyncSession,
    title: str,
    description: str,
    prompt: str,
    window_start: time = time(16, 0),
    window_end: time = time(22, 0),
    reminder_at: time = time(21, 0),
) -> Reglament:
    raise NotImplementedError


async def next_version(session: AsyncSession) -> int:
    raise NotImplementedError


def in_window(reglament: Reglament, local_time: time) -> bool:
    raise NotImplementedError
