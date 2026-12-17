from datetime import UTC, date, datetime, time

import pytest

from daily_reports.apps.bot.scheduler import tick
from daily_reports.apps.bot.texts import t
from daily_reports.config import settings
from daily_reports.domain.models import EmployeeStatus, Pause, PauseReason, PauseStatus, Report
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
    await make_reglament()
    await setup_team(session, make_employee)
    bot = FakeBot()
    await tick(bot, WINDOW_END_UTC)
    assert len(bot.sent) == 1
    target, text, _ = bot.sent[0]
    assert target == MANAGER
    assert text == t(
        "summary",
        date="2026-01-12",
        submitted="Submitted",
        not_submitted="Waiting",
        paused="Paused",
    )


async def test_summary_empty_groups(session, make_employee, make_reglament):
    await make_reglament()
    bot = FakeBot()
    await tick(bot, WINDOW_END_UTC)
    dash = t("summary_empty_group")
    assert bot.sent[0][1] == t(
        "summary", date="2026-01-12", submitted=dash, not_submitted=dash, paused=dash
    )


async def test_failed_reminder_does_not_stop_the_loop(session, make_employee, make_reglament):
    await make_reglament(reminder_at=time(21, 0))
    first = await make_employee()
    second = await make_employee()
    bot = FakeBot(fail_for={chat_id(first)})
    await tick(bot, REMINDER_UTC)
    assert [c for c, _, _ in bot.sent] == [chat_id(second)]
