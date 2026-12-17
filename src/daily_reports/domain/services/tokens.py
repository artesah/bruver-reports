import hashlib
import secrets
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from daily_reports.domain.models import McpToken


def generate() -> tuple[str, str]:
    token = secrets.token_urlsafe(32)
    return token, hash_token(token)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def issue(session: AsyncSession, name: str, expires_at: datetime) -> tuple[McpToken, str]:
    plaintext, token_hash = generate()
    token = McpToken(name=name, token_hash=token_hash, expires_at=expires_at)
    session.add(token)
    await session.flush()
    return token, plaintext


async def verify(session: AsyncSession, token: str, now: datetime) -> McpToken | None:
    row = await session.scalar(select(McpToken).where(McpToken.token_hash == hash_token(token)))
    if row is None or row.revoked_at is not None or row.expires_at <= now:
        return None
    row.last_used_at = now
    await session.flush()
    return row


async def revoke(session: AsyncSession, token_id: int, now: datetime) -> None:
    row = await session.get(McpToken, token_id)
    if row is not None and row.revoked_at is None:
        row.revoked_at = now
        await session.flush()
