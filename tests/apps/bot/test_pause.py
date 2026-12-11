from datetime import UTC, date, datetime, timedelta

import pytest
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from sqlalchemy import select

from daily_reports.apps.bot.handlers.pause import PauseStates, pick_comment
from daily_reports.apps.bot.texts import t
from daily_reports.config import settings
from daily_reports.domain.models import EmployeeStatus, Pause, PauseReason, PauseStatus
from tests.apps.bot.fakes import FakeBot, make_message

MANAGER = 999
ASKED = datetime(2026, 1, 12, 16, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def manager(monkeypatch):
    monkeypatch.setattr(settings, "manager_telegram_id", MANAGER)


async def comment_state(employee) -> FSMContext:
    chat_id = employee.chat.telegram_chat_id
    state = FSMContext(MemoryStorage(), StorageKey(bot_id=1, chat_id=chat_id, user_id=chat_id))
    await state.set_state(PauseStates.comment)
    await state.update_data(
        employee_id=employee.id,
        name=employee.name,
        start="2026-01-13",
        end="2026-01-14",
        reason=PauseReason.other.value,
        comment_until=(ASKED + timedelta(minutes=15)).isoformat(),
    )
    return state


async def test_comment_creates_pending_pause_and_notifies_manager(session, make_employee):
    employee = await make_employee()
    state = await comment_state(employee)
    bot = FakeBot()
    message = make_message(
        chat_id=employee.chat.telegram_chat_id, text="Family matters", date=ASKED
    )
    await pick_comment(message, state, bot)
    assert message.answer.await_args.args[0] == t("pause_sent")
    pause = await session.scalar(select(Pause))
    assert (pause.date_from, pause.date_to) == (date(2026, 1, 13), date(2026, 1, 14))
    assert pause.status == PauseStatus.pending
    assert pause.reason_comment == "Family matters"
    assert bot.sent[0][0] == MANAGER
    assert await state.get_state() is None


async def test_late_text_is_passed_on_as_a_report(session, make_employee):
    employee = await make_employee()
    state = await comment_state(employee)
    message = make_message(
        chat_id=employee.chat.telegram_chat_id,
        text="Fixed the bug",
        date=ASKED + timedelta(hours=20),
    )
    with pytest.raises(SkipHandler):
        await pick_comment(message, state, FakeBot())
    assert await state.get_state() is None
    assert await session.scalar(select(Pause)) is None


async def test_too_long_comment_is_asked_again(session, make_employee):
    employee = await make_employee()
    state = await comment_state(employee)
    message = make_message(chat_id=employee.chat.telegram_chat_id, text="x" * 501, date=ASKED)
    await pick_comment(message, state, FakeBot())
    assert message.answer.await_args.args[0] == t("pause_comment_too_long", limit=500)
    assert await state.get_state() == PauseStates.comment.state


async def test_blocked_employee_cannot_finish_pause(session, make_employee):
    employee = await make_employee()
    state = await comment_state(employee)
    employee.status = EmployeeStatus.blocked
    await session.commit()
    bot = FakeBot()
    message = make_message(chat_id=employee.chat.telegram_chat_id, text="Trip", date=ASKED)
    await pick_comment(message, state, bot)
    assert message.answer.await_args.args[0] == t("start_blocked")
    assert await session.scalar(select(Pause)) is None
    assert bot.sent == []
