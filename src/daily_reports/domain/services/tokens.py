from datetime import datetime

from sqlalchemy.ext.asyncio import AsyncSession

from daily_reports.domain.models import McpToken


def generate() -> tuple[str, str]:
    raise NotImplementedError


def hash_token(token: str) -> str:
    raise NotImplementedError


async def issue(session: AsyncSession, name: str, expires_at: datetime) -> tuple[McpToken, str]:
    raise NotImplementedError


async def verify(session: AsyncSession, token: str, now: datetime) -> McpToken | None:
    raise NotImplementedError


async def revoke(session: AsyncSession, token_id: int, now: datetime) -> None:
    raise NotImplementedError
