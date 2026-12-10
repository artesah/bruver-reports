from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from daily_reports.domain.models import Employee, FragmentSource, Reglament


class Graph(Protocol):
    async def ainvoke(self, state: dict[str, Any]) -> dict[str, Any]: ...


class Outcome(StrEnum):
    no_reglament = "no_reglament"
    outside_window = "outside_window"
    retry = "retry"
    irrelevant = "irrelevant"
    saved_after_submit = "saved_after_submit"
    check_failed = "check_failed"
    accepted = "accepted"
    rejected = "rejected"


@dataclass
class IntakeResult:
    outcome: Outcome
    reason: str | None = None
    reglament: Reglament | None = None


async def process_message(
    session: AsyncSession,
    graph: Graph,
    employee: Employee,
    source: FragmentSource,
    text: str | None,
    load_audio: Callable[[], Awaitable[bytes]] | None,
    received_at: datetime,
) -> IntakeResult:
    raise NotImplementedError
