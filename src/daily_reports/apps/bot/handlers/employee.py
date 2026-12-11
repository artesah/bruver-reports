import logging
from datetime import time

from aiogram import Bot, Router
from aiogram.exceptions import TelegramBadRequest
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, ReactionTypeEmoji

from daily_reports.apps.bot.handlers.manager import access_keyboard
from daily_reports.apps.bot.texts import t
from daily_reports.clients.db import session_factory
from daily_reports.config import settings
from daily_reports.domain.models import Employee, EmployeeStatus, FragmentSource
from daily_reports.domain.services import employees, intake, reglaments
from daily_reports.domain.services.intake import Graph, IntakeResult, Outcome

logger = logging.getLogger(__name__)

router = Router()

STATUS_KEYS = {
    EmployeeStatus.pending: "start_pending",
    EmployeeStatus.rejected: "start_needed",
    EmployeeStatus.blocked: "start_blocked",
}


def format_time(value: time) -> str:
    return value.strftime("%H:%M")


def status_text(employee: Employee | None) -> str | None:
    if employee is None:
        return t("start_needed")
    key = STATUS_KEYS.get(employee.status)
    return t(key, employee.chat.language) if key else None


def outcome_text(result: IntakeResult, language: str) -> str:
    if result.outcome == Outcome.outside_window:
        return t(
            "outside_window",
            language,
            start=format_time(result.reglament.window_start),
            end=format_time(result.reglament.window_end),
        )
    if result.outcome in (Outcome.accepted, Outcome.rejected):
        return t(result.outcome.value, language, reason=result.reason)
    return t(result.outcome.value, language)


async def load_employee(chat_id: int) -> Employee | None:
    async with session_factory() as session:
        return await employees.get_by_telegram_chat_id(session, chat_id)


@router.message(CommandStart())
async def start(message: Message, bot: Bot):
    user = message.from_user
    if user.id == settings.manager_telegram_id:
        await message.answer(t("manager_start"))
        return
    async with session_factory() as session:
        employee, send_request = await employees.register(
            session, message.chat.id, user.username, user.full_name
        )
        await session.commit()
    language = employee.chat.language
    if send_request:
        await message.answer(t("start_request_sent", language))
        text = t("manager_access_request", name=employee.name, username=user.username or "-")
        await bot.send_message(
            settings.manager_telegram_id, text, reply_markup=access_keyboard(employee.id)
        )
        return
    await message.answer(status_text(employee) or t("help", language))


@router.message(Command("reglament"))
async def show_reglament(message: Message):
    employee = await load_employee(message.chat.id)
    text = status_text(employee)
    if text:
        await message.answer(text)
        return
    language = employee.chat.language
    async with session_factory() as session:
        reglament = await reglaments.get_current(session)
    if reglament is None:
        await message.answer(t("no_reglament", language))
        return
    await message.answer(
        t(
            "reglament",
            language,
            title=reglament.title,
            version=reglament.version,
            description=reglament.description,
            start=format_time(reglament.window_start),
            end=format_time(reglament.window_end),
        )
    )


@router.message(lambda message: message.text or message.voice)
async def handle_message(message: Message, bot: Bot, graph: Graph):
    if message.text and message.text.startswith("/"):
        return
    employee = await load_employee(message.chat.id)
    text = status_text(employee)
    if text:
        await message.answer(text)
        return
    try:
        await message.react([ReactionTypeEmoji(emoji="👀")])
    except TelegramBadRequest:
        logger.warning("Could not react to message in chat %s", message.chat.id, exc_info=True)
    voice = message.voice is not None
    load_audio = None
    if voice:

        async def load_audio() -> bytes:
            return (await bot.download(message.voice)).getvalue()

    async with session_factory() as session:
        result = await intake.process_message(
            session,
            graph,
            employee,
            FragmentSource.voice if voice else FragmentSource.text,
            message.text,
            load_audio,
            message.date,
        )
    await message.answer(outcome_text(result, employee.chat.language))


@router.message()
async def handle_unsupported(message: Message):
    employee = await load_employee(message.chat.id)
    await message.answer(status_text(employee) or t("unsupported", employee.chat.language))
