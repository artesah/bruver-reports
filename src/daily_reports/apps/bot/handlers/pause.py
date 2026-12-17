import logging
from datetime import UTC, date, datetime, timedelta

from aiogram import Bot, Router, F
from aiogram.filters import Command, or_f
from aiogram.dispatcher.event.bases import SkipHandler
from aiogram.exceptions import TelegramAPIError
from aiogram.filters.callback_data import CallbackData
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from daily_reports.apps.bot.calendar import (
    CalendarCb,
    month_allowed,
    month_keyboard,
    picked_day,
)
from daily_reports.apps.bot.handlers.employee import load_employee, status_text
from daily_reports.apps.bot.handlers.manager import pause_keyboard
from daily_reports.apps.bot.texts import t
from daily_reports.clients.db import session_factory
from daily_reports.config import settings
from daily_reports.domain.clock import local_date
from daily_reports.domain.models import PauseReason
from daily_reports.domain.services import pauses

logger = logging.getLogger(__name__)

router = Router()

MAX_DAYS = 30
MAX_COMMENT = 500
COMMENT_TIMEOUT = timedelta(minutes=15)
DAYS_PER_ROW = 6


class PauseStates(StatesGroup):
    start = State()
    end_mode = State()
    end_date = State()
    reason = State()
    comment = State()


class DaysCb(CallbackData, prefix="pdays"):
    count: int


class EndDateCb(CallbackData, prefix="pend"):
    pass


class ReasonCb(CallbackData, prefix="preason"):
    reason: PauseReason


def days_keyboard() -> InlineKeyboardMarkup:
    buttons = [
        InlineKeyboardButton(text=str(n), callback_data=DaysCb(count=n).pack())
        for n in range(1, MAX_DAYS + 1)
    ]
    rows = [buttons[i : i + DAYS_PER_ROW] for i in range(0, len(buttons), DAYS_PER_ROW)]
    rows.append([InlineKeyboardButton(text=t("button_end_date"), callback_data=EndDateCb().pack())])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def reason_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(f"reason_{reason.value}"), callback_data=ReasonCb(reason=reason).pack()
                )
                for reason in PauseReason
            ]
        ]
    )


def is_plain_text(message: Message) -> bool:
    return bool(message.text) and not message.text.startswith("/")


async def pick_date(callback: CallbackQuery, data: CalendarCb, minimum: date) -> date | None:
    if data.action == "nav":
        if month_allowed(data.year, data.month, minimum):
            await callback.message.edit_reply_markup(
                reply_markup=month_keyboard(data.year, data.month, minimum)
            )
        await callback.answer()
        return None
    if data.action != "day":
        await callback.answer()
        return None
    picked = picked_day(data, minimum)
    if picked is None:
        await callback.answer(t("invalid_date"), show_alert=True)
    return picked


@router.message(Command("pause"))
async def pause_command(message: Message, state: FSMContext):
    employee = await load_employee(message.chat.id)
    text = status_text(employee)
    if text:
        await message.answer(text)
        return
    today = local_date(message.date)
    await state.clear()
    await state.set_state(PauseStates.start)
    await state.update_data(employee_id=employee.id, name=employee.name, today=today.isoformat())
    await message.answer(
        t("pause_pick_start"), reply_markup=month_keyboard(today.year, today.month, today)
    )


@router.callback_query(CalendarCb.filter(), PauseStates.start)
async def pick_start(callback: CallbackQuery, callback_data: CalendarCb, state: FSMContext):
    minimum = date.fromisoformat((await state.get_data())["today"])
    start = await pick_date(callback, callback_data, minimum)
    if start is None:
        return
    await state.update_data(start=start.isoformat())
    await state.set_state(PauseStates.end_mode)
    await callback.message.edit_text(t("pause_pick_end_mode"), reply_markup=days_keyboard())
    await callback.answer()


@router.callback_query(DaysCb.filter(), PauseStates.end_mode)
async def pick_days(callback: CallbackQuery, callback_data: DaysCb, state: FSMContext):
    if not 1 <= callback_data.count <= MAX_DAYS:
        await callback.answer(t("invalid_date"), show_alert=True)
        return
    start = date.fromisoformat((await state.get_data())["start"])
    await ask_reason(callback, state, start + timedelta(days=callback_data.count - 1))


@router.callback_query(EndDateCb.filter(), PauseStates.end_mode)
async def pick_end_mode(callback: CallbackQuery, state: FSMContext):
    start = date.fromisoformat((await state.get_data())["start"])
    await state.set_state(PauseStates.end_date)
    await callback.message.edit_text(
        t("pause_pick_end_date"), reply_markup=month_keyboard(start.year, start.month, start)
    )
    await callback.answer()


@router.callback_query(CalendarCb.filter(), PauseStates.end_date)
async def pick_end(callback: CallbackQuery, callback_data: CalendarCb, state: FSMContext):
    start = date.fromisoformat((await state.get_data())["start"])
    end = await pick_date(callback, callback_data, start)
    if end is not None:
        await ask_reason(callback, state, end)


async def ask_reason(callback: CallbackQuery, state: FSMContext, end: date):
    await state.update_data(end=end.isoformat())
    await state.set_state(PauseStates.reason)
    await callback.message.edit_text(t("pause_pick_reason"), reply_markup=reason_keyboard())
    await callback.answer()


@router.callback_query(ReasonCb.filter(), PauseStates.reason)
async def pick_reason(
    callback: CallbackQuery, callback_data: ReasonCb, state: FSMContext, bot: Bot
):
    if callback_data.reason == PauseReason.other:
        await state.update_data(
            reason=callback_data.reason.value,
            comment_until=(datetime.now(UTC) + COMMENT_TIMEOUT).isoformat(),
        )
        await state.set_state(PauseStates.comment)
        await callback.message.edit_text(t("pause_enter_comment"))
        await callback.answer()
        return
    await callback.message.edit_text(
        await submit(bot, state, callback.message.chat.id, callback_data.reason, None)
    )
    await callback.answer()


@router.message(PauseStates.comment, is_plain_text)
async def pick_comment(message: Message, state: FSMContext, bot: Bot):
    if message.date > datetime.fromisoformat((await state.get_data())["comment_until"]):
        await state.clear()
        raise SkipHandler()
    comment = message.text.strip()
    if not comment:
        await message.answer(t("pause_enter_comment"))
        return
    if len(comment) > MAX_COMMENT:
        await message.answer(t("pause_comment_too_long", limit=MAX_COMMENT))
        return
    await message.answer(await submit(bot, state, message.chat.id, PauseReason.other, comment))


async def submit(
    bot: Bot, state: FSMContext, chat_id: int, reason: PauseReason, comment: str | None
) -> str:
    data = await state.get_data()
    await state.clear()
    refused = status_text(await load_employee(chat_id))
    if refused:
        return refused
    date_from = date.fromisoformat(data["start"])
    date_to = date.fromisoformat(data["end"])
    async with session_factory() as session:
        pause = await pauses.request(
            session, data["employee_id"], date_from, date_to, reason, comment
        )
        await session.commit()
    text = t(
        "manager_pause_request",
        name=data["name"],
        date_from=date_from.isoformat(),
        date_to=date_to.isoformat(),
        reason=comment or t(f"reason_{reason.value}"),
    )
    try:
        await bot.send_message(
            settings.manager_telegram_id, text, reply_markup=pause_keyboard(pause.id)
        )
    except TelegramAPIError:
        logger.exception("Pause request %s was not sent to the manager", pause.id)
    return t("pause_sent")


@router.callback_query(
    or_f(CalendarCb.filter(), DaysCb.filter(), EndDateCb.filter(), ReasonCb.filter())
)
async def stale(callback: CallbackQuery):
    await callback.answer(t("pause_stale"), show_alert=True)
