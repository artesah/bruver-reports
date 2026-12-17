import asyncio
import logging
import sys

from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage, SimpleEventIsolation
from aiogram.types import ErrorEvent

from daily_reports.apps.bot.handlers import employee, manager, pause
from daily_reports.apps.bot.scheduler import create_scheduler
from daily_reports.clients.llm import LLMClient
from daily_reports.config import settings
from daily_reports.domain.graph.graph import build_graph

logger = logging.getLogger(__name__)


async def log_error(event: ErrorEvent) -> bool:
    logger.error("Update processing failed", exc_info=event.exception)
    return True


async def run():
    bot = Bot(settings.bot_token)
    dp = Dispatcher(storage=MemoryStorage(), events_isolation=SimpleEventIsolation())
    dp["graph"] = build_graph(
        LLMClient(
            settings.openrouter_api_key, settings.openrouter_base_url, settings.llm_max_tokens
        )
    )
    dp.errors.register(log_error)
    dp.include_routers(manager.router, pause.router, employee.router)
    scheduler = create_scheduler(bot)
    scheduler.start()
    await dp.start_polling(bot)


def main():
    logging.basicConfig(level=logging.INFO, stream=sys.stdout)
    asyncio.run(run())


if __name__ == "__main__":
    main()
