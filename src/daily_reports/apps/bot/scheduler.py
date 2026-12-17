import logging
from datetime import UTC, date, datetime, time

from aiogram import Bot
from apscheduler.schedulers.asyncio import AsyncIOScheduler

from daily_reports.apps.bot.texts import t
from daily_reports.clients.db import session_factory
from daily_reports.config import settings
from daily_reports.domain.clock import is_weekend, to_local
from daily_reports.domain.models import Employee
from daily_reports.domain.services import reglaments, statuses
from daily_reports.domain.services.statuses import Summary

logger = logging.getLogger(__name__)


def summary_lines(group: list[Employee], summary: Summary) -> str:
    lines = []
    for employee in group:
        fragments = summary.fragments.get(employee.id, 0)
        accepted_at = summary.accepted_at.get(employee.id)
        if accepted_at:
            time = to_local(accepted_at).strftime("%H:%M")
            lines.append(
                t("summary_line_accepted", name=employee.name, fragments=fragments, time=time)
            )
        else:
            lines.append(t("summary_line", name=employee.name, fragments=fragments))
    return "\n".join(lines) or t("summary_empty_group")


def summary_text(day: date, start: time, end: time, summary: Summary) -> str:
    total = len(summary.submitted) + len(summary.not_submitted) + len(summary.paused)
    return t(
        "summary",
        date=day.isoformat(),
        start=start.strftime("%H:%M"),
        end=end.strftime("%H:%M"),
        total=total,
        submitted_count=len(summary.submitted),
        not_submitted_count=len(summary.not_submitted),
        paused_count=len(summary.paused),
        submitted=summary_lines(summary.submitted, summary),
        not_submitted=summary_lines(summary.not_submitted, summary),
        paused=summary_lines(summary.paused, summary),
    )


async def tick(bot: Bot, now: datetime):
    local = to_local(now)
    day = local.date()
    minute = (local.hour, local.minute)
    async with session_factory() as session:
        reglament = await reglaments.get_current(session)
        if reglament is None or is_weekend(day):
            return
        to_remind = []
        summary = None
        if minute == (reglament.reminder_at.hour, reglament.reminder_at.minute):
            to_remind = await statuses.get_to_remind(session, day)
        if minute == (reglament.window_end.hour, reglament.window_end.minute):
            summary = await statuses.get_summary(session, day)
    for employee in to_remind:
        try:
            await bot.send_message(
                employee.chat.telegram_chat_id, t("reminder", employee.chat.language)
            )
            logger.info("Reminder sent to employee %s", employee.id)
        except Exception:
            logger.exception("Reminder failed for employee %s", employee.id)
    if summary is not None:
        text = summary_text(day, reglament.window_start, reglament.window_end, summary)
        await bot.send_message(settings.manager_telegram_id, text)


async def run_tick(bot: Bot):
    await tick(bot, datetime.now(UTC))


def create_scheduler(bot: Bot) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=UTC)
    scheduler.add_job(run_tick, "cron", second=0, args=[bot], misfire_grace_time=30)
    return scheduler
