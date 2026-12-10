from sqlalchemy.ext.asyncio import AsyncSession

from daily_reports.domain.models import Employee


async def get_by_telegram_chat_id(session: AsyncSession, telegram_chat_id: int) -> Employee | None:
    raise NotImplementedError


async def register(
    session: AsyncSession, telegram_chat_id: int, username: str | None, full_name: str
) -> tuple[Employee, bool]:
    raise NotImplementedError


async def decide(session: AsyncSession, employee_id: int, approve: bool) -> Employee | None:
    raise NotImplementedError


async def list_active(session: AsyncSession) -> list[Employee]:
    raise NotImplementedError
