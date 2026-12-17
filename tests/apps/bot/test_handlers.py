import pytest
from sqlalchemy import select

from daily_reports.apps.bot.handlers.employee import handle_message, start
from daily_reports.apps.bot.handlers.manager import AccessDecision, decide_access
from daily_reports.apps.bot.texts import t
from daily_reports.config import settings
from daily_reports.domain.models import Employee, EmployeeStatus
from tests.apps.bot.fakes import FakeBot, FakeGraph, make_callback, make_message

MANAGER = 999


@pytest.fixture(autouse=True)
def manager(monkeypatch):
    monkeypatch.setattr(settings, "manager_telegram_id", MANAGER)


def replied(message):
    return message.answer.await_args.args[0]


async def test_unknown_user_is_asked_to_start():
    message = make_message(chat_id=5, text="hello")
    await handle_message(message, FakeBot(), FakeGraph({}))
    assert replied(message) == t("start_needed")
    message.react.assert_not_awaited()


async def test_pending_user_gets_status_without_reaction(make_employee):
    employee = await make_employee(status=EmployeeStatus.pending)
    message = make_message(chat_id=employee.chat.telegram_chat_id, text="hello")
    await handle_message(message, FakeBot(), FakeGraph({}))
    assert replied(message) == t("start_pending")
    message.react.assert_not_awaited()


async def test_accepted_day(make_employee, make_reglament):
    await make_reglament()
    employee = await make_employee()
    graph = FakeGraph(
        {"relevant": True, "text": "did things", "accepted": True, "reason": "good", "content": "c"}
    )
    message = make_message(chat_id=employee.chat.telegram_chat_id, text="did things")
    await handle_message(message, FakeBot(), graph)
    message.react.assert_awaited_once()
    assert replied(message) == t("accepted", reason="good")


async def test_outside_window(make_employee, make_reglament):
    await make_reglament()
    employee = await make_employee()
    message = make_message(chat_id=employee.chat.telegram_chat_id, text="early")
    message.date = message.date.replace(hour=5)
    await handle_message(message, FakeBot(), FakeGraph({}))
    assert replied(message) == t("outside_window", start="16:00", end="22:00")


async def test_start_registers_and_notifies_manager(session):
    bot = FakeBot()
    message = make_message(chat_id=77, username="newbie", full_name="New Person")
    await start(message, bot)
    assert replied(message) == t("start_request_sent")
    target, text, kwargs = bot.sent[0]
    assert target == MANAGER
    assert text == t("manager_access_request", name="New Person", username="newbie")
    assert kwargs["reply_markup"] is not None
    employee = await session.scalar(select(Employee))
    assert employee.status == EmployeeStatus.pending


async def test_start_again_while_pending(make_employee):
    employee = await make_employee(status=EmployeeStatus.pending)
    bot = FakeBot()
    message = make_message(chat_id=employee.chat.telegram_chat_id)
    await start(message, bot)
    assert replied(message) == t("start_pending")
    assert bot.sent == []


async def test_manager_approves(session, make_employee):
    employee = await make_employee(status=EmployeeStatus.pending, name="Pat")
    bot = FakeBot()
    callback = make_callback(MANAGER)
    await decide_access(callback, AccessDecision(employee_id=employee.id, approve=True), bot)
    assert [(c, text) for c, text, _ in bot.sent] == [
        (employee.chat.telegram_chat_id, f"{t('access_approved')}\n\n{t('help')}"),
        (employee.chat.telegram_chat_id, t("consent")),
    ]
    callback.message.edit_text.assert_awaited_once_with(t("manager_access_approved", name="Pat"))
    await session.refresh(employee)
    assert employee.status == EmployeeStatus.active


async def test_manager_rejects(session, make_employee):
    employee = await make_employee(status=EmployeeStatus.pending, name="Pat")
    chat_id = employee.chat.telegram_chat_id
    bot = FakeBot()
    callback = make_callback(MANAGER)
    await decide_access(callback, AccessDecision(employee_id=employee.id, approve=False), bot)
    assert [(c, text) for c, text, _ in bot.sent] == [(chat_id, t("access_rejected"))]
    callback.message.edit_text.assert_awaited_once_with(t("manager_access_rejected", name="Pat"))
    session.expire_all()
    assert await session.scalar(select(Employee)) is None


async def test_manager_decision_twice(make_employee):
    employee = await make_employee(status=EmployeeStatus.active)
    bot = FakeBot()
    callback = make_callback(MANAGER)
    await decide_access(callback, AccessDecision(employee_id=employee.id, approve=False), bot)
    assert callback.answer.await_args.args[0] == t("manager_already_decided")
    assert bot.sent == []


async def test_non_manager_callback_ignored(session, make_employee):
    employee = await make_employee(status=EmployeeStatus.pending)
    bot = FakeBot()
    callback = make_callback(123)
    await decide_access(callback, AccessDecision(employee_id=employee.id, approve=True), bot)
    assert bot.sent == []
    callback.message.edit_text.assert_not_awaited()
    await session.refresh(employee)
    assert employee.status == EmployeeStatus.pending


async def test_manager_start_is_not_registered(session):
    message = make_message(chat_id=MANAGER, text="/start")
    bot = FakeBot()
    await start(message, bot)
    assert replied(message) == t("manager_start")
    assert await session.scalar(select(Employee)) is None
    assert bot.sent == []
