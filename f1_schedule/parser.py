from datetime import datetime, timezone
from typing import Any
from zoneinfo import ZoneInfo

from .models import Result, Session, Standing


UTC = timezone.utc
MOSCOW = ZoneInfo("Europe/Moscow")
TRACK_SESSIONS = {
    "Practice 1",
    "Practice 2",
    "Practice 3",
    "Qualifying",
    "Sprint",
    "Sprint Qualifying",
    "Sprint Shootout",
    "Race",
}


def _parse_datetime(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO 8601 string")
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError(f"{field} must include a timezone")
    return parsed.astimezone(UTC)


def parse_sessions(
    payload: Any,
    meeting_names: dict[int, str] | None = None,
) -> list[Session]:
    if not isinstance(payload, list):
        raise ValueError("OpenF1 sessions response must be a JSON list")

    meeting_names = meeting_names or {}
    sessions: list[Session] = []
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError("OpenF1 session records must be JSON objects")
        if item.get("is_cancelled") is True or item.get("session_name") not in TRACK_SESSIONS:
            continue
        try:
            meeting_key = int(item["meeting_key"])
            country = str(item["country_name"])
            sessions.append(
                Session(
                    key=int(item["session_key"]),
                    meeting_key=meeting_key,
                    meeting_name=meeting_names.get(
                        meeting_key,
                        f"{country} Grand Prix",
                    ),
                    location=str(item["location"]),
                    country=country,
                    name=str(item["session_name"]),
                    starts_at=_parse_datetime(item["date_start"], "date_start"),
                    ends_at=_parse_datetime(item["date_end"], "date_end"),
                )
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid OpenF1 session record: {item!r}") from exc
    return sessions


def parse_meeting_names(payload: Any) -> dict[int, str]:
    if not isinstance(payload, list):
        raise ValueError("OpenF1 meetings response must be a JSON list")
    names: dict[int, str] = {}
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError("OpenF1 meeting records must be JSON objects")
        if item.get("is_cancelled") is True:
            continue
        try:
            names[int(item["meeting_key"])] = str(item["meeting_name"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid OpenF1 meeting record: {item!r}") from exc
    return names


def _last_number(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, list):
        for item in reversed(value):
            if isinstance(item, (int, float)):
                return float(item)
    return None


def _last_value(value: Any) -> Any:
    if isinstance(value, list):
        return next((item for item in reversed(value) if item is not None), None)
    return value


def parse_results(payload: Any, drivers_payload: Any) -> list[Result]:
    if not isinstance(payload, list) or not isinstance(drivers_payload, list):
        raise ValueError("OpenF1 results and drivers responses must be JSON lists")

    drivers: dict[int, dict[str, Any]] = {}
    for driver in drivers_payload:
        if isinstance(driver, dict) and "driver_number" in driver:
            drivers[int(driver["driver_number"])] = driver

    results: list[Result] = []
    for row in payload:
        if not isinstance(row, dict):
            raise ValueError("OpenF1 result records must be JSON objects")
        try:
            number = int(row["driver_number"])
            position = int(row["position"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid OpenF1 result record: {row!r}") from exc

        driver = drivers.get(number, {})
        name = driver.get("name_acronym") or driver.get("full_name") or f"#{number}"
        team = driver.get("team_name") or "Команда неизвестна"
        status = (
            "DSQ" if row.get("dsq") else
            "DNS" if row.get("dns") else
            "DNF" if row.get("dnf") else None
        )
        if status:
            detail = status
        elif position == 1:
            detail = "Победитель"
        else:
            raw_gap = _last_value(row.get("gap_to_leader"))
            gap = _last_number(raw_gap)
            if gap is not None:
                detail = f"+{gap:.3f} с"
            elif isinstance(raw_gap, str):
                detail = raw_gap
            else:
                detail = "Финишировал"
        results.append(Result(position=position, driver=str(name), team=str(team), detail=detail))

    return sorted(results, key=lambda result: result.position)


def parse_driver_standings(payload: Any, drivers_payload: Any) -> list[Standing]:
    if not isinstance(payload, list) or not isinstance(drivers_payload, list):
        raise ValueError("OpenF1 standings and drivers responses must be JSON lists")

    drivers = {
        int(driver["driver_number"]): driver
        for driver in drivers_payload
        if isinstance(driver, dict) and "driver_number" in driver
    }
    standings: list[Standing] = []
    for row in payload:
        if not isinstance(row, dict):
            raise ValueError("OpenF1 driver standings records must be JSON objects")
        try:
            driver_number = int(row["driver_number"])
            position = int(row["position_current"])
            points = float(row["points_current"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid OpenF1 driver standing: {row!r}") from exc
        driver = drivers.get(driver_number, {})
        name = driver.get("full_name") or driver.get("name_acronym") or f"#{driver_number}"
        standings.append(Standing(position=position, name=str(name), points=points))
    return sorted(standings, key=lambda standing: standing.position)


def parse_team_standings(payload: Any) -> list[Standing]:
    if not isinstance(payload, list):
        raise ValueError("OpenF1 team standings response must be a JSON list")

    standings: list[Standing] = []
    for row in payload:
        if not isinstance(row, dict):
            raise ValueError("OpenF1 team standings records must be JSON objects")
        try:
            position = int(row["position_current"])
            name = str(row["team_name"])
            points = float(row["points_current"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid OpenF1 team standing: {row!r}") from exc
        standings.append(Standing(position=position, name=name, points=points))
    return sorted(standings, key=lambda standing: standing.position)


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
