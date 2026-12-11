from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from daily_reports.domain.models import Chat, Employee, EmployeeStatus


async def get_by_telegram_chat_id(session: AsyncSession, telegram_chat_id: int) -> Employee | None:
    return await session.scalar(
        select(Employee)
        .join(Chat)
        .where(Chat.telegram_chat_id == telegram_chat_id)
        .options(selectinload(Employee.chat))
    )


async def register(
    session: AsyncSession, telegram_chat_id: int, username: str | None, full_name: str
) -> tuple[Employee, bool]:
    chat = await session.scalar(select(Chat).where(Chat.telegram_chat_id == telegram_chat_id))
    if chat is None:
        chat = Chat(telegram_chat_id=telegram_chat_id, username=username, full_name=full_name)
        session.add(chat)
    else:
        chat.username = username
        chat.full_name = full_name
    employee = await session.scalar(
        select(Employee).where(Employee.chat == chat).options(selectinload(Employee.chat))
    )
    if employee is None:
        employee = Employee(chat=chat, name=full_name, status=EmployeeStatus.pending)
        session.add(employee)
        send_request = True
    elif employee.status == EmployeeStatus.rejected:
        employee.status = EmployeeStatus.pending
        send_request = True
    else:
        send_request = False
    await session.flush()
    return employee, send_request


async def decide(
    session: AsyncSession, employee_id: int, approve: bool, now: datetime
) -> Employee | None:
    employee = await session.scalar(
        select(Employee).where(Employee.id == employee_id).options(selectinload(Employee.chat))
    )
    if employee is None or employee.status != EmployeeStatus.pending:
        return None
    employee.status = EmployeeStatus.active if approve else EmployeeStatus.rejected
    if approve and employee.activated_at is None:
        employee.activated_at = now
    await session.flush()
    return employee


async def list_active(session: AsyncSession) -> list[Employee]:
    result = await session.scalars(
        select(Employee)
        .where(Employee.status == EmployeeStatus.active)
        .order_by(Employee.name)
        .options(selectinload(Employee.chat))
    )
    return list(result)
