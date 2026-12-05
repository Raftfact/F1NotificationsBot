import logging
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError

from .messages import (
    format_next_session,
    format_results,
    format_schedule,
    format_standings,
)
from .models import Session
from .parser import (
    parse_driver_standings,
    parse_results,
    parse_team_standings,
)
from .scheduler import F1ScheduleWatcher


logger = logging.getLogger(__name__)
UTC = timezone.utc
RESULT_SESSION_NAMES = {
    "race": {"Race"},
    "qualifying": {"Qualifying"},
    "sprint_qualifying": {"Sprint Qualifying", "Sprint Shootout"},
    "sprint": {"Sprint"},
    "practice_1": {"Practice 1"},
    "practice_2": {"Practice 2"},
    "practice_3": {"Practice 3"},
}


class F1ScheduleQueries:
    def __init__(self, watcher: F1ScheduleWatcher) -> None:
        self.watcher = watcher

    async def refresh(self) -> str:
        try:
            await self.watcher.refresh_schedule(force=True)
        except RuntimeError as exc:
            return str(exc)
        return f"Календарь обновлён. Загружено сессий: {len(self.watcher.sessions)}."

    async def upcoming_schedule(self) -> str:
        try:
            await self.watcher.refresh_schedule()
        except RuntimeError as exc:
            return str(exc)

        upcoming = self._upcoming_sessions()
        if not upcoming:
            return "В расписании пока нет предстоящих сессий."
        meeting_key = upcoming[0].meeting_key
        weekend = [session for session in upcoming if session.meeting_key == meeting_key]
        return format_schedule(upcoming[0].meeting_name, weekend)

    async def next_session(self) -> str:
        try:
            await self.watcher.refresh_schedule()
        except RuntimeError as exc:
            return str(exc)

        upcoming = self._upcoming_sessions()
        if not upcoming:
            return "В расписании пока нет предстоящих сессий."
        return format_next_session(upcoming[0], datetime.now(UTC))

    async def latest_results(self, result_type: str = "race") -> str:
        if result_type not in RESULT_SESSION_NAMES:
            return "Неизвестный тип результатов."
        try:
            await self.watcher.refresh_schedule()
        except RuntimeError as exc:
            return str(exc)

        now = datetime.now(UTC)
        candidates = [
            session
            for session in self.watcher.sessions
            if session.name in RESULT_SESSION_NAMES[result_type] and session.ends_at <= now
        ]
        if not candidates:
            labels = {
                "race": "гонок",
                "qualifying": "квалификаций",
                "sprint_qualifying": "спринт-квалификаций",
                "sprint": "спринтов",
                "practice_1": "первых практик",
                "practice_2": "вторых практик",
                "practice_3": "третьих практик",
            }
            return f"В календаре пока нет завершившихся {labels[result_type]}."

        session = max(candidates, key=lambda item: item.ends_at)
        try:
            result_payload, drivers_payload = await self.watcher.client.results_for(session.key)
            results = parse_results(result_payload, drivers_payload)
        except HTTPError as exc:
            logger.warning(
                "OpenF1 returned HTTP %s for session results (session_key=%s)",
                exc.code,
                session.key,
            )
            if exc.code == 429:
                return "OpenF1 временно ограничил частоту запросов. Попробуй через минуту."
            return f"OpenF1 вернул HTTP {exc.code} при загрузке результатов."
        except (URLError, TimeoutError, ValueError, TypeError, KeyError):
            logger.exception("Could not retrieve results for session %s", session.key)
            return "Не удалось получить результаты из OpenF1. Попробуй позже."
        if not results:
            return f"Результаты сессии «{session.name}» пока не опубликованы."
        return format_results(session, results)

    async def season_standings(self, classification: str = "drivers") -> str:
        if classification not in {"drivers", "constructors"}:
            return "Неизвестный тип зачёта."
        try:
            await self.watcher.refresh_schedule()
        except RuntimeError as exc:
            return str(exc)

        now = datetime.now(UTC)
        races = [
            session
            for session in self.watcher.sessions
            if session.name == "Race" and session.ends_at <= now
        ]
        if not races:
            return "В расписании пока нет завершившихся гонок для сезонного зачёта."
        latest_race = max(races, key=lambda session: session.ends_at)
        try:
            if classification == "drivers":
                standings_payload = await self.watcher.client.get(
                    "championship_drivers",
                    session_key=latest_race.key,
                )
                drivers_payload = await self.watcher.client.get(
                    "drivers",
                    session_key=latest_race.key,
                )
                standings = parse_driver_standings(standings_payload, drivers_payload)
                title = f"🏆 Личный зачёт пилотов — сезон {latest_race.starts_at.year}"
            else:
                standings_payload = await self.watcher.client.get(
                    "championship_teams",
                    session_key=latest_race.key,
                )
                standings = parse_team_standings(standings_payload)
                title = f"🏆 Кубок конструкторов — сезон {latest_race.starts_at.year}"
        except HTTPError as exc:
            logger.warning(
                "OpenF1 returned HTTP %s for %s standings (session_key=%s)",
                exc.code,
                classification,
                latest_race.key,
            )
            if exc.code == 429:
                return "OpenF1 временно ограничил частоту запросов. Попробуй через минуту."
            return f"OpenF1 вернул HTTP {exc.code} при загрузке зачёта."
        except (URLError, TimeoutError, ValueError, TypeError, KeyError):
            logger.exception("Could not retrieve %s standings", classification)
            return "Не удалось получить сезонный зачёт из OpenF1. Попробуй позже."
        if not standings:
            return "Данные сезонного зачёта пока не опубликованы."
        return format_standings(title, standings)

    def _upcoming_sessions(self) -> list[Session]:
        now = datetime.now(UTC)
        return sorted(
            (session for session in self.watcher.sessions if session.starts_at > now),
            key=lambda session: session.starts_at,
        )
