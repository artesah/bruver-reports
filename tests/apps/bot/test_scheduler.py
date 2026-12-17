from datetime import UTC, date, datetime, time

import pytest

from daily_reports.apps.bot.scheduler import tick
from daily_reports.apps.bot.texts import t
from daily_reports.config import settings
from daily_reports.domain.models import (
    EmployeeStatus,
    FragmentSource,
    Pause,
    PauseReason,
    PauseStatus,
    Report,
)
from daily_reports.domain.services import reports
from tests.apps.bot.fakes import FakeBot

MANAGER = 999
REMINDER_UTC = datetime(2026, 1, 12, 19, 0, tzinfo=UTC)
WINDOW_END_UTC = datetime(2026, 1, 12, 20, 0, tzinfo=UTC)
DAY = date(2026, 1, 12)


@pytest.fixture(autouse=True)
def manager(monkeypatch):
    monkeypatch.setattr(settings, "manager_telegram_id", MANAGER)


def chat_id(employee):
    return employee.chat.telegram_chat_id


async def setup_team(session, make_employee):
    submitted = await make_employee(name="Submitted")
    paused = await make_employee(name="Paused")
    waiting = await make_employee(name="Waiting")
    await make_employee(status=EmployeeStatus.pending, name="Pending")
    session.add(Report(employee_id=submitted.id, date=DAY, submitted=True))
    session.add(
        Pause(
            employee_id=paused.id,
            date_from=DAY,
            date_to=DAY,
            reason=PauseReason.vacation,
            status=PauseStatus.approved,
        )
    )
    await session.commit()
    return submitted, paused, waiting


async def test_reminder_goes_only_to_those_who_owe_a_report(session, make_employee, make_reglament):
    await make_reglament()
    _, _, waiting = await setup_team(session, make_employee)
    bot = FakeBot()
    await tick(bot, REMINDER_UTC)
    assert [(c, text) for c, text, _ in bot.sent] == [(chat_id(waiting), t("reminder"))]


async def test_nothing_on_weekend(session, make_employee, make_reglament):
    await make_reglament()
    await setup_team(session, make_employee)
    bot = FakeBot()
    await tick(bot, datetime(2026, 1, 10, 19, 0, tzinfo=UTC))
    await tick(bot, datetime(2026, 1, 10, 20, 0, tzinfo=UTC))
    assert bot.sent == []


async def test_nothing_at_other_minutes(session, make_employee, make_reglament):
    await make_reglament()
    await setup_team(session, make_employee)
    bot = FakeBot()
    await tick(bot, datetime(2026, 1, 12, 19, 1, tzinfo=UTC))
    await tick(bot, datetime(2026, 1, 12, 18, 0, tzinfo=UTC))
    assert bot.sent == []


async def test_nothing_without_reglament(session, make_employee):
    await setup_team(session, make_employee)
    bot = FakeBot()
    await tick(bot, REMINDER_UTC)
    await tick(bot, WINDOW_END_UTC)
    assert bot.sent == []


async def test_summary_at_window_end(session, make_employee, make_reglament):
    reglament = await make_reglament()
    submitted, _, waiting = await setup_team(session, make_employee)
    for minute, accepted in [(10, False), (40, True)]:
        report, fragment = await reports.add_fragment(
            session,
            submitted.id,
            DAY,
            FragmentSource.text,
            "x",
            datetime(2026, 1, 12, 16, minute, tzinfo=UTC),
        )
        await reports.save_check(session, report, fragment, reglament.id, accepted, "r", None)
    await reports.add_fragment(
        session,
        waiting.id,
        DAY,
        FragmentSource.voice,
        "y",
        datetime(2026, 1, 12, 17, 0, tzinfo=UTC),
    )
    await session.commit()
    bot = FakeBot()
    await tick(bot, WINDOW_END_UTC)
    assert len(bot.sent) == 1
    target, text, _ = bot.sent[0]
    assert target == MANAGER
    assert text == (
        "Summary for 2026-01-12, window 16:00–22:00\n\n"
        "✅ Submitted 1/3:\nSubmitted – fragments: 2, accepted 18:40\n\n"
        "❌ Not submitted 1/3:\nWaiting – fragments: 1\n\n"
        "⏸️ Paused 1/3:\nPaused – fragments: 0"
    )


async def test_summary_empty_groups(session, make_employee, make_reglament):
    await make_reglament()
    bot = FakeBot()
    await tick(bot, WINDOW_END_UTC)
    assert bot.sent[0][1] == (
        "Summary for 2026-01-12, window 16:00–22:00\n\n"
        "✅ Submitted 0/0:\n–\n\n❌ Not submitted 0/0:\n–\n\n⏸️ Paused 0/0:\n–"
    )


async def test_failed_reminder_does_not_stop_the_loop(session, make_employee, make_reglament):
    await make_reglament(reminder_at=time(21, 0))
    first = await make_employee()
    second = await make_employee()
    bot = FakeBot(fail_for={chat_id(first)})
    await tick(bot, REMINDER_UTC)
    assert [c for c, _, _ in bot.sent] == [chat_id(second)]
