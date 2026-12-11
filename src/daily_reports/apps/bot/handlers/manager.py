from datetime import UTC, datetime

from aiogram import Bot, Router
from aiogram.filters.callback_data import CallbackData
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup

from daily_reports.apps.bot.texts import t
from daily_reports.clients.db import session_factory
from daily_reports.config import settings
from daily_reports.domain.services import employees, pauses

router = Router()


class AccessDecision(CallbackData, prefix="access"):
    employee_id: int
    approve: bool


class PauseDecision(CallbackData, prefix="pdecision"):
    pause_id: int
    approve: bool


def _keyboard(approve_data: CallbackData, reject_data: CallbackData) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=t("button_approve"), callback_data=approve_data.pack()),
                InlineKeyboardButton(text=t("button_reject"), callback_data=reject_data.pack()),
            ]
        ]
    )


def access_keyboard(employee_id: int) -> InlineKeyboardMarkup:
    return _keyboard(
        AccessDecision(employee_id=employee_id, approve=True),
        AccessDecision(employee_id=employee_id, approve=False),
    )


def pause_keyboard(pause_id: int) -> InlineKeyboardMarkup:
    return _keyboard(
        PauseDecision(pause_id=pause_id, approve=True),
        PauseDecision(pause_id=pause_id, approve=False),
    )


@router.callback_query(AccessDecision.filter())
async def decide_access(callback: CallbackQuery, callback_data: AccessDecision, bot: Bot):
    if callback.from_user.id != settings.manager_telegram_id:
        await callback.answer()
        return
    async with session_factory() as session:
        employee = await employees.decide(
            session, callback_data.employee_id, callback_data.approve, datetime.now(UTC)
        )
        await session.commit()
    if employee is None:
        await callback.answer(t("manager_already_decided"), show_alert=True)
        return
    key = "manager_access_approved" if callback_data.approve else "manager_access_rejected"
    await callback.message.edit_text(t(key, name=employee.name))
    await callback.answer()
    language = employee.chat.language
    chat_id = employee.chat.telegram_chat_id
    if callback_data.approve:
        text = f"{t('access_approved', language)}\n\n{t('help', language)}"
        await bot.send_message(chat_id, text)
        await bot.send_message(chat_id, t("consent", language))
    else:
        await bot.send_message(chat_id, t("access_rejected", language))


@router.callback_query(PauseDecision.filter())
async def decide_pause(callback: CallbackQuery, callback_data: PauseDecision, bot: Bot):
    if callback.from_user.id != settings.manager_telegram_id:
        await callback.answer()
        return
    async with session_factory() as session:
        pause = await pauses.decide(session, callback_data.pause_id, callback_data.approve)
        await session.commit()
    if pause is None:
        await callback.answer(t("manager_already_decided"), show_alert=True)
        return
    key = "manager_pause_approved" if callback_data.approve else "manager_pause_rejected"
    await callback.message.edit_text(t(key, name=pause.employee.name))
    await callback.answer()
    chat = pause.employee.chat
    key = "pause_approved" if callback_data.approve else "pause_rejected"
    text = t(
        key, chat.language, date_from=pause.date_from.isoformat(), date_to=pause.date_to.isoformat()
    )
    await bot.send_message(chat.telegram_chat_id, text)
