from datetime import time

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from daily_reports.domain.models import Reglament


async def get_current(session: AsyncSession) -> Reglament | None:
    return await session.scalar(select(Reglament).order_by(Reglament.version.desc()).limit(1))


async def create(
    session: AsyncSession,
    title: str,
    description: str,
    prompt: str,
    window_start: time = time(16, 0),
    window_end: time = time(22, 0),
    reminder_at: time = time(21, 0),
) -> Reglament:
    reglament = Reglament(
        version=await next_version(session),
        title=title,
        description=description,
        prompt=prompt,
        window_start=window_start,
        window_end=window_end,
        reminder_at=reminder_at,
    )
    session.add(reglament)
    await session.flush()
    return reglament


async def next_version(session: AsyncSession) -> int:
    return (await session.scalar(select(func.coalesce(func.max(Reglament.version), 0)))) + 1


def in_window(reglament: Reglament, local_time: time) -> bool:
    return reglament.window_start <= local_time < reglament.window_end
