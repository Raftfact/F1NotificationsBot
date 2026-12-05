import asyncio
import logging
import os
from pathlib import Path

from dotenv import load_dotenv

from discord_bot.bot import DiscordBot
from f1_schedule.openf1_client import OpenF1Client
from f1_schedule.queries import F1ScheduleQueries
from f1_schedule.scheduler import F1ScheduleWatcher
from f1_schedule.storage import NotificationStore
from telegram_bot.bot import TelegramBot


def required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(f"Environment variable {name} is required")
    return value


def parse_discord_channel_id(value: str) -> int:
    return _parse_discord_id(value, "DISCORD_CHANNEL_ID")


def parse_discord_role_id(value: str) -> int:
    return _parse_discord_id(value, "DISCORD_ROLE_ID")


def _parse_discord_id(value: str, variable_name: str) -> int:
    normalized = value.strip()
    if not normalized.isascii() or not normalized.isdecimal():
        raise ValueError(
            f"{variable_name} must be a numeric Discord ID without brackets or quotes"
        )
    discord_id = int(normalized)
    if discord_id <= 0:
        raise ValueError(f"{variable_name} must be greater than zero")
    return discord_id


async def run() -> None:
    discord_channel_id = parse_discord_channel_id(required_env("DISCORD_CHANNEL_ID"))
    discord_role_id = parse_discord_role_id(required_env("DISCORD_ROLE_ID"))
    discord_bot = DiscordBot(
        required_env("DISCORD_TOKEN"),
        discord_channel_id,
        discord_role_id,
    )
    telegram_token = os.getenv("TELEGRAM_BOT_TOKEN")
    telegram_chat_id = os.getenv("TELEGRAM_CHAT_ID")
    if bool(telegram_token) != bool(telegram_chat_id):
        raise ValueError("Set both TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID, or leave both empty")
    senders = [discord_bot]
    if telegram_token and telegram_chat_id:
        senders.append(TelegramBot(telegram_token, telegram_chat_id))
        logging.info("Telegram notifications enabled")

    watcher = F1ScheduleWatcher(
        client=OpenF1Client(),
        store=NotificationStore(Path(os.getenv("DATABASE_PATH", "./data/notifications.sqlite3"))),
        senders=senders,
        refresh_hours=int(os.getenv("SCHEDULE_REFRESH_HOURS", "6")),
        poll_seconds=int(os.getenv("POLL_SECONDS", "60")),
        results_delay_minutes=int(os.getenv("RESULTS_DELAY_MINUTES", "15")),
    )
    discord_bot.register_commands(F1ScheduleQueries(watcher))
    discord_task = asyncio.create_task(discord_bot.start(discord_bot.token))
    ready_task = asyncio.create_task(discord_bot.wait_until_ready())
    watcher_task: asyncio.Task[None] | None = None

    try:
        done, _ = await asyncio.wait(
            {discord_task, ready_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        if discord_task in done:
            ready_task.cancel()
            await asyncio.gather(ready_task, return_exceptions=True)
            await discord_task
            raise RuntimeError("Discord connection closed before the scheduler started")
        await ready_task
        logging.info("Discord connected; starting schedule watcher")
        watcher_task = asyncio.create_task(watcher.run())
        done, _ = await asyncio.wait(
            {watcher_task, discord_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in done:
            await task
        raise RuntimeError("A bot service stopped unexpectedly")
    finally:
        if watcher_task is not None and not watcher_task.done():
            watcher_task.cancel()
            await asyncio.gather(watcher_task, return_exceptions=True)
        await discord_bot.close()
        if not discord_task.done():
            await discord_task


def main() -> None:
    load_dotenv()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        logging.info("Bot stopped")


if __name__ == "__main__":
    main()
