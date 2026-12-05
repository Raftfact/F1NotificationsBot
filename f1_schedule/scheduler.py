import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Protocol
from urllib.error import HTTPError, URLError

import aiohttp
import discord

from .messages import (
    format_results,
    format_schedule,
    format_session_reminder,
)
from .models import Session
from .openf1_client import OpenF1Client
from .parser import parse_results, parse_sessions
from .storage import NotificationStore


logger = logging.getLogger(__name__)
UTC = timezone.utc
PRACTICE_REMINDER = timedelta(hours=24)
SESSION_REMINDER = timedelta(hours=1)
RESULTS_LOOKBACK = timedelta(hours=48)
ROLE_MENTION_SESSIONS = {"Race", "Qualifying", "Sprint"}


class MessageSender(Protocol):
    destination: str

    async def send_message(self, message: str, *, mention_role: bool = False) -> None: ...


class F1ScheduleWatcher:
    def __init__(
        self,
        client: OpenF1Client,
        store: NotificationStore,
        senders: list[MessageSender],
        refresh_hours: int = 6,
        poll_seconds: int = 60,
        results_delay_minutes: int = 15,
    ) -> None:
        if min(refresh_hours, poll_seconds, results_delay_minutes) <= 0:
            raise ValueError("Refresh, polling, and results delay must be positive")
        self.client = client
        self.store = store
        self.senders = senders
        self.refresh_interval = timedelta(hours=refresh_hours)
        self.poll_seconds = poll_seconds
        self.results_delay = timedelta(minutes=results_delay_minutes)
        self.sessions: list[Session] = []
        self.refresh_at = datetime.min.replace(tzinfo=UTC)
        self.schedule_loaded = False
        self.refresh_error: str | None = None
        self._refresh_lock = asyncio.Lock()

    async def run(self) -> None:
        while True:
            await self.run_once(datetime.now(UTC))
            await asyncio.sleep(self.poll_seconds)

    async def run_once(self, now: datetime) -> None:
        now = now.astimezone(UTC)
        try:
            await self.refresh_schedule(now=now)
        except RuntimeError:
            return

        await self._send_weekend_schedules(now)
        await self._send_session_reminders(now)
        await self._send_results(now)

    async def refresh_schedule(
        self,
        now: datetime | None = None,
        force: bool = False,
    ) -> None:
        now = (now or datetime.now(UTC)).astimezone(UTC)
        async with self._refresh_lock:
            if not force and now < self.refresh_at:
                if not self.schedule_loaded:
                    raise RuntimeError(
                        self.refresh_error or "Не удалось загрузить календарь Formula 1."
                    )
                return
            try:
                session_payload, meeting_names = await self.client.sessions_and_meetings(now.year)
                self.sessions = parse_sessions(session_payload, meeting_names)
            except HTTPError as exc:
                logger.warning("OpenF1 returned HTTP %s when refreshing the schedule", exc.code)
                self.refresh_at = now + timedelta(minutes=5)
                if exc.code == 401:
                    self.refresh_error = (
                        "OpenF1 временно ограничил доступ к API во время live-сессии "
                        "(HTTP 401). Повтори запрос после завершения сессии."
                    )
                else:
                    self.refresh_error = f"OpenF1 вернул HTTP {exc.code} при загрузке календаря."
                raise RuntimeError(self.refresh_error) from exc
            except (URLError, TimeoutError, ValueError) as exc:
                logger.exception("Could not refresh F1 schedule")
                self.refresh_at = now + timedelta(minutes=5)
                self.refresh_error = "Не удалось загрузить календарь Formula 1."
                raise RuntimeError(self.refresh_error) from exc
            self.refresh_at = now + self.refresh_interval
            self.schedule_loaded = True
            self.refresh_error = None
            logger.info("Loaded %d F1 sessions", len(self.sessions))

    async def _send_weekend_schedules(self, now: datetime) -> None:
        meetings: dict[int, list[Session]] = {}
        for session in self.sessions:
            meetings.setdefault(session.meeting_key, []).append(session)

        for meeting_key, sessions in meetings.items():
            practices = [session for session in sessions if session.name == "Practice 1"]
            if not practices:
                continue
            first_practice = min(practices, key=lambda session: session.starts_at)
            remaining = first_practice.starts_at - now
            if timedelta(0) < remaining <= PRACTICE_REMINDER:
                message = format_schedule(first_practice.meeting_name, sessions)
                await self._deliver(f"schedule:{meeting_key}", message, mention_role=True)

    async def _send_session_reminders(self, now: datetime) -> None:
        for session in self.sessions:
            remaining = session.starts_at - now
            if timedelta(0) < remaining <= SESSION_REMINDER:
                await self._deliver(
                    f"reminder:{session.key}",
                    format_session_reminder(session),
                    mention_role=session.name in ROLE_MENTION_SESSIONS,
                )

    async def _send_results(self, now: datetime) -> None:
        for session in self.sessions:
            if not session.has_results or session.ends_at + self.results_delay > now:
                continue
            if session.ends_at < now - RESULTS_LOOKBACK:
                continue

            notification_key = f"results:{session.key}"
            if all(self.store.was_sent(notification_key, sender.destination) for sender in self.senders):
                continue
            try:
                result_payload, drivers_payload = await self.client.results_for(session.key)
                results = parse_results(result_payload, drivers_payload)
            except (URLError, TimeoutError, ValueError, TypeError, KeyError):
                logger.exception("Could not load results for session %s", session.key)
                continue
            if results:
                await self._deliver(
                    notification_key,
                    format_results(session, results),
                    mention_role=session.name in ROLE_MENTION_SESSIONS,
                )

    async def _deliver(
        self,
        key: str,
        message: str,
        *,
        mention_role: bool = False,
    ) -> None:
        for sender in self.senders:
            if self.store.was_sent(key, sender.destination):
                continue
            try:
                await sender.send_message(message, mention_role=mention_role)
            except (
                aiohttp.ClientError,
                discord.DiscordException,
                json.JSONDecodeError,
                RuntimeError,
                TimeoutError,
                URLError,
            ):
                logger.exception("Could not send %s notification to %s", key, sender.destination)
            else:
                self.store.mark_sent(key, sender.destination)
                logger.info("Sent %s notification to %s", key, sender.destination)
