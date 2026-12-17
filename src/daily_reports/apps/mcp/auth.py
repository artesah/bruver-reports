from datetime import UTC, datetime

from fastmcp.server.auth import AccessToken, TokenVerifier

from daily_reports.clients.db import session_factory
from daily_reports.domain.services import tokens


class DbTokenVerifier(TokenVerifier):
    async def verify_token(self, token: str) -> AccessToken | None:
        async with session_factory() as session:
            row = await tokens.verify(session, token, datetime.now(UTC))
            await session.commit()
            if row is None:
                return None
            return AccessToken(
                token=token,
                client_id=row.name,
                scopes=[],
                expires_at=int(row.expires_at.timestamp()),
            )
