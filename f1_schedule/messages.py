from datetime import datetime
from zoneinfo import ZoneInfo

from .models import Result, Session, Standing


MOSCOW = ZoneInfo("Europe/Moscow")


def format_schedule(meeting_name: str, sessions: list[Session]) -> str:
    ordered = sorted(sessions, key=lambda session: session.starts_at)
    place = ordered[0].location if ordered else ""
    lines = [f"🏁 Расписание: {meeting_name} — {place}"]
    lines.extend(
        f"• {session.name}: {session.starts_at.astimezone(MOSCOW):%d.%m %H:%M} МСК"
        for session in ordered
    )
    return "\n".join(lines)


def format_session_reminder(session: Session) -> str:
    return (
        f"🏎️ Через час: {session.name}\n"
        f"{session.meeting_name} — {session.location}, {session.country}\n"
        f"Старт: {session.starts_at.astimezone(MOSCOW):%d.%m.%Y %H:%M} МСК"
    )


def format_next_session(session: Session, now: datetime) -> str:
    remaining = session.starts_at - now
    total_minutes = max(0, int(remaining.total_seconds() // 60))
    hours, minutes = divmod(total_minutes, 60)
    if hours:
        starts_in = f"{hours} ч. {minutes} мин."
    else:
        starts_in = f"{minutes} мин."
    return (
        f"⏭️ Следующая сессия: {session.name}\n"
        f"{session.meeting_name} — {session.location}, {session.country}\n"
        f"Начало: {session.starts_at.astimezone(MOSCOW):%d.%m.%Y %H:%M} МСК (через {starts_in})"
    )


def format_results(session: Session, results: list[Result]) -> str:
    title = f"🏆 Результаты: {session.meeting_name} — {session.name}"
    lines = [
        f"{result.position}. {result.driver} ({result.team}) — {result.detail}"
        for result in results
    ]
    return "\n".join([title, *lines])


def format_standings(title: str, standings: list[Standing]) -> str:
    lines = [
        f"{standing.position}. {standing.name} — {standing.points:g} очков"
        for standing in standings
    ]
    return "\n".join([title, *lines])
