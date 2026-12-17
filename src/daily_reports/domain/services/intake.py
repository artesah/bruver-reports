import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Any, Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from daily_reports.clients import storage
from daily_reports.domain.clock import to_local
from daily_reports.domain.models import Employee, Fragment, FragmentSource, Reglament
from daily_reports.domain.services import reglaments, reports

logger = logging.getLogger(__name__)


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
    reglament = await reglaments.get_current(session)
    if reglament is None:
        return IntakeResult(Outcome.no_reglament)
    local = to_local(received_at)
    if not reglaments.in_window(reglament, local.time()):
        return IntakeResult(Outcome.outside_window, reglament=reglament)
    day = local.date()
    report = await reports.get_day_report(session, employee.id, day)
    fragments = (
        [{"created_at": f.created_at, "text": f.text} for f in report.fragments] if report else []
    )
    already_submitted = report.submitted if report else False
    try:
        audio = await load_audio() if source == FragmentSource.voice and load_audio else None
        result = await graph.ainvoke(
            {
                "kind": source.value,
                "text": text,
                "audio": audio,
                "language": employee.chat.language,
                "reglament_prompt": reglament.prompt,
                "instruction": employee.instruction,
                "fragments": fragments,
                "already_submitted": already_submitted,
                "check_failed": False,
            }
        )
    except Exception:
        logger.exception("Report processing failed for employee %s", employee.id)
        return IntakeResult(Outcome.retry)
    if not result["relevant"]:
        return IntakeResult(Outcome.irrelevant)
    report, fragment = await reports.add_fragment(
        session, employee.id, day, source, result["text"], received_at
    )
    if audio and storage.enabled():
        await save_voice(fragment, audio, day, employee.id)
    if already_submitted:
        await session.commit()
        return IntakeResult(Outcome.saved_after_submit)
    if result.get("check_failed"):
        await session.commit()
        return IntakeResult(Outcome.check_failed)
    await reports.save_check(
        session,
        report,
        fragment,
        reglament.id,
        result["accepted"],
        result["reason"],
        result.get("content"),
    )
    await session.commit()
    outcome = Outcome.accepted if result["accepted"] else Outcome.rejected
    return IntakeResult(outcome, reason=result["reason"])


async def save_voice(fragment: Fragment, audio: bytes, day: date, employee_id: int) -> None:
    key = storage.voice_key(day, employee_id, fragment.id)
    try:
        await storage.upload(key, audio, "audio/ogg")
    except Exception:
        logger.exception("Voice upload failed for fragment %s", fragment.id)
        return
    fragment.audio_key = key
