from datetime import UTC, datetime

import pytest

from daily_reports.domain.models import EmployeeStatus
from daily_reports.domain.services import employees

NOW = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)


async def test_register_creates_pending(session):
    employee, send = await employees.register(session, 1, "bob", "Bob Smith")
    assert send is True
    assert employee.status == EmployeeStatus.pending
    assert employee.name == "Bob Smith"
    assert employee.chat.username == "bob"


@pytest.mark.parametrize(
    "status,expected_send,expected_status",
    [
        (EmployeeStatus.pending, False, EmployeeStatus.pending),
        (EmployeeStatus.active, False, EmployeeStatus.active),
        (EmployeeStatus.blocked, False, EmployeeStatus.blocked),
    ],
)
async def test_register_existing(session, make_employee, status, expected_send, expected_status):
    existing = await make_employee(status=status)
    chat_id = existing.chat.telegram_chat_id
    employee, send = await employees.register(session, chat_id, "new_name", "New Full")
    assert send is expected_send
    assert employee.id == existing.id
    assert employee.status == expected_status
    assert employee.chat.username == "new_name"
    assert employee.chat.full_name == "New Full"


async def test_register_existing_chat_without_employee(session):
    employee, _ = await employees.register(session, 5, "a", "A")
    await session.commit()
    again, send = await employees.register(session, 5, "a", "A")
    assert again.id == employee.id
    assert send is False


async def test_get_by_telegram_chat_id(session, make_employee):
    employee = await make_employee(status=EmployeeStatus.blocked)
    found = await employees.get_by_telegram_chat_id(session, employee.chat.telegram_chat_id)
    assert found.id == employee.id
    assert found.chat.telegram_chat_id == employee.chat.telegram_chat_id
    assert await employees.get_by_telegram_chat_id(session, 999) is None


async def test_approve_pending(session, make_employee):
    employee = await make_employee(status=EmployeeStatus.pending)
    decided = await employees.decide(session, employee.id, True, NOW)
    assert decided.status == EmployeeStatus.active
    assert decided.activated_at == NOW
    assert decided.chat is not None


@pytest.mark.parametrize("status", [EmployeeStatus.active, EmployeeStatus.blocked])
async def test_decide_not_pending(session, make_employee, status):
    employee = await make_employee(status=status)
    assert await employees.decide(session, employee.id, True, NOW) is None
    assert employee.status == status


async def test_reapproval_keeps_first_activation(session, make_employee):
    employee = await make_employee(status=EmployeeStatus.pending)
    await employees.decide(session, employee.id, True, NOW)
    employee.status = EmployeeStatus.pending
    later = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    decided = await employees.decide(session, employee.id, True, later)
    assert decided.activated_at == NOW


async def test_reject_removes_request_so_start_sends_a_new_one(session, make_employee):
    employee = await make_employee(status=EmployeeStatus.pending)
    chat_id = employee.chat.telegram_chat_id
    chat_pk = employee.chat_id
    rejected = await employees.decide(session, employee.id, False, NOW)
    await session.commit()
    assert rejected.chat.telegram_chat_id == chat_id
    assert await employees.get_by_telegram_chat_id(session, chat_id) is None
    again, send = await employees.register(session, chat_id, "user", "User")
    assert send is True
    assert again.status == EmployeeStatus.pending
    assert again.chat.id == chat_pk


async def test_decide_missing(session):
    assert await employees.decide(session, 12345, True, NOW) is None


async def test_list_active(session, make_employee):
    await make_employee(name="Zed")
    await make_employee(name="Anna")
    await make_employee(name="Hidden", status=EmployeeStatus.blocked)
    await make_employee(name="Waiting", status=EmployeeStatus.pending)
    result = await employees.list_active(session)
    assert [e.name for e in result] == ["Anna", "Zed"]
    assert all(e.chat is not None for e in result)
