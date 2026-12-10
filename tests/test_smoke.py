from sqlalchemy import select

from daily_reports.domain.models import Chat


async def test_db_ready(session, make_employee, make_reglament):
    employee = await make_employee()
    await make_reglament()
    chat = await session.scalar(select(Chat))
    assert chat.id == employee.chat_id


async def test_db_cleaned(session):
    assert (await session.scalar(select(Chat))) is None
