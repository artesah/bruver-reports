import os
from datetime import time

import pytest
from alembic import command
from alembic.config import Config

_container = None


def pytest_configure(config):
    global _container
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        from testcontainers.community.postgres import PostgresContainer

        _container = PostgresContainer("postgres:17-alpine", driver="asyncpg")
        _container.start()
        url = _container.get_connection_url()
    os.environ["DATABASE_URL"] = url
    command.upgrade(Config("alembic.ini"), "head")


def pytest_unconfigure(config):
    if _container is not None:
        _container.stop()


@pytest.fixture(autouse=True)
async def clean_db():
    yield
    from sqlalchemy import text

    from daily_reports.clients.db import engine
    from daily_reports.domain.models import Base

    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    async with engine.begin() as conn:
        await conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
async def session():
    from daily_reports.clients.db import session_factory

    async with session_factory() as s:
        yield s


@pytest.fixture
def make_employee(session):
    from daily_reports.domain.models import Chat, Employee, EmployeeStatus

    counter = iter(range(1000, 10**6))

    async def make(
        status: EmployeeStatus = EmployeeStatus.active,
        name: str | None = None,
        instruction: str | None = None,
        external_data: dict | None = None,
    ) -> Employee:
        telegram_id = next(counter)
        chat = Chat(telegram_chat_id=telegram_id, username=f"user{telegram_id}", full_name="Test")
        employee = Employee(
            chat=chat,
            name=name or f"Employee {telegram_id}",
            status=status,
            instruction=instruction,
            external_data=external_data,
        )
        session.add(employee)
        await session.commit()
        return employee

    return make


@pytest.fixture
def make_reglament(session):
    from sqlalchemy import func, select, update

    from daily_reports.domain.models import Reglament

    async def make(
        window_start: time = time(16, 0),
        window_end: time = time(22, 0),
        reminder_at: time = time(21, 0),
        prompt: str = "List done tasks and plans for tomorrow.",
        active: bool = True,
    ) -> Reglament:
        version = (await session.scalar(select(func.coalesce(func.max(Reglament.version), 0)))) + 1
        if active:
            await session.execute(update(Reglament).values(is_active=False))
        reglament = Reglament(
            version=version,
            title="Daily report",
            description="Tell what you did today.",
            prompt=prompt,
            window_start=window_start,
            window_end=window_end,
            reminder_at=reminder_at,
            is_active=active,
        )
        session.add(reglament)
        await session.commit()
        return reglament

    return make
