import asyncio
import json
import ssl
import time
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import certifi


class OpenF1Client:
    BASE_URL = "https://api.openf1.org/v1"
    TLS_CONTEXT = ssl.create_default_context(cafile=certifi.where())

    async def get(self, endpoint: str, **params: str | int) -> Any:
        return await asyncio.to_thread(self._get_sync, endpoint, params)

    def _get_sync(self, endpoint: str, params: dict[str, str | int]) -> Any:
        query = urlencode(params)
        url = f"{self.BASE_URL}/{endpoint}?{query}"
        request = Request(url, headers={"User-Agent": "F1NotificationsBot/1.0"})
        for attempt in range(3):
            try:
                with urlopen(request, timeout=20, context=self.TLS_CONTEXT) as response:
                    return json.loads(response.read())
            except HTTPError as exc:
                if exc.code != 429 or attempt == 2:
                    raise
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                try:
                    delay = float(retry_after) if retry_after else float(attempt + 1)
                except ValueError:
                    delay = float(attempt + 1)
                exc.close()
                time.sleep(min(max(delay, 1.0), 60.0))
        raise RuntimeError("OpenF1 request retry loop exited unexpectedly")

    async def sessions_and_meetings(self, year: int) -> tuple[list[dict[str, Any]], dict[int, str]]:
        from .parser import parse_meeting_names

        sessions: list[dict[str, Any]] = []
        meeting_names: dict[int, str] = {}
        for schedule_year in (year, year + 1):
            year_sessions = await self.get("sessions", year=schedule_year)
            year_meetings = await self.get("meetings", year=schedule_year)
            sessions.extend(year_sessions)
            meeting_names.update(parse_meeting_names(year_meetings))
        return sessions, meeting_names

    async def results_for(self, session_key: int) -> tuple[Any, Any]:
        results = await self.get("session_result", session_key=session_key)
        drivers = await self.get("drivers", session_key=session_key)
        return results, drivers
