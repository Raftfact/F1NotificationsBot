import asyncio
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError

from f1_schedule.queries import F1ScheduleQueries
from f1_schedule.scheduler import F1ScheduleWatcher
from f1_schedule.storage import NotificationStore


UTC = timezone.utc


def session_record(key, name, starts_at, ends_at, meeting_key):
    return {
        "session_key": key,
        "meeting_key": meeting_key,
        "session_name": name,
        "date_start": starts_at.isoformat(),
        "date_end": ends_at.isoformat(),
        "location": "Melbourne",
        "country_name": "Australia",
        "is_cancelled": False,
    }


class FakeClient:
    def __init__(self, sessions):
        self.sessions = sessions
        self.refresh_calls = 0
        self.result_calls = []
        self.endpoint_calls = []
        self.schedule_error = None
        self.result_error = None

    async def sessions_and_meetings(self, year):
        self.refresh_calls += 1
        if self.schedule_error is not None:
            raise self.schedule_error
        return self.sessions, {
            10: "Old Grand Prix",
            11: "Australian Grand Prix",
        }

    async def results_for(self, session_key):
        self.result_calls.append(session_key)
        if self.result_error is not None:
            raise self.result_error
        return (
            [{"position": 1, "driver_number": 63, "gap_to_leader": 0}],
            [{"driver_number": 63, "name_acronym": "RUS", "team_name": "Mercedes"}],
        )

    async def get(self, endpoint, **params):
        self.endpoint_calls.append((endpoint, params["session_key"]))
        if endpoint == "championship_drivers":
            return [
                {"driver_number": 63, "position_current": 1, "points_current": 100},
                {"driver_number": 12, "position_current": 2, "points_current": 90},
            ]
        if endpoint == "championship_teams":
            return [
                {"team_name": "Mercedes", "position_current": 1, "points_current": 190},
                {"team_name": "Ferrari", "position_current": 2, "points_current": 160},
            ]
        if endpoint == "drivers":
            return [
                {"driver_number": 63, "full_name": "George Russell"},
                {"driver_number": 12, "full_name": "Kimi Antonelli"},
            ]
        raise AssertionError(f"Unexpected endpoint: {endpoint}")


class ScheduleQueryTests(unittest.TestCase):
    def make_queries(self, directory):
        now = datetime.now(UTC)
        sessions = [
            session_record(1, "Race", now - timedelta(hours=4), now - timedelta(hours=2), 10),
            session_record(2, "Qualifying", now - timedelta(hours=3), now - timedelta(hours=2), 11),
            session_record(3, "Race", now - timedelta(hours=2), now - timedelta(minutes=30), 11),
            session_record(6, "Sprint", now - timedelta(hours=1), now - timedelta(minutes=45), 11),
            session_record(7, "Practice 2", now - timedelta(hours=5), now - timedelta(hours=4), 11),
            session_record(8, "Sprint Shootout", now - timedelta(hours=6), now - timedelta(hours=5), 11),
            session_record(4, "Practice 1", now + timedelta(days=1), now + timedelta(days=1, hours=1), 11),
            session_record(5, "Qualifying", now + timedelta(days=2), now + timedelta(days=2, hours=1), 11),
        ]
        client = FakeClient(sessions)
        watcher = F1ScheduleWatcher(
            client=client,
            store=NotificationStore(Path(directory) / "notifications.sqlite3"),
            senders=[],
        )
        return F1ScheduleQueries(watcher), client

    def test_latest_results_defaults_to_latest_completed_race(self):
        with tempfile.TemporaryDirectory() as directory:
            queries, client = self.make_queries(directory)
            response = asyncio.run(queries.latest_results())

        self.assertIn("Australian Grand Prix — Race", response)
        self.assertEqual(client.result_calls, [3])

    def test_latest_results_selects_qualifying(self):
        with tempfile.TemporaryDirectory() as directory:
            queries, client = self.make_queries(directory)
            response = asyncio.run(queries.latest_results("qualifying"))

        self.assertIn("Australian Grand Prix — Qualifying", response)
        self.assertEqual(client.result_calls, [2])

    def test_latest_results_selects_sprint(self):
        with tempfile.TemporaryDirectory() as directory:
            queries, client = self.make_queries(directory)
            response = asyncio.run(queries.latest_results("sprint"))

        self.assertIn("Australian Grand Prix — Sprint", response)
        self.assertEqual(client.result_calls, [6])

    def test_latest_results_reports_openf1_rate_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            queries, client = self.make_queries(directory)
            client.result_error = HTTPError("https://api.openf1.org", 429, "Too Many Requests", {}, None)
            response = asyncio.run(queries.latest_results())

        self.assertIn("ограничил частоту запросов", response)

    def test_latest_results_can_select_practice_or_sprint_qualifying(self):
        with tempfile.TemporaryDirectory() as directory:
            queries, client = self.make_queries(directory)
            practice = asyncio.run(queries.latest_results("practice_2"))
            shootout = asyncio.run(queries.latest_results("sprint_qualifying"))

        self.assertIn("Australian Grand Prix — Practice 2", practice)
        self.assertIn("Australian Grand Prix — Sprint Shootout", shootout)
        self.assertEqual(client.result_calls, [7, 8])

    def test_schedule_and_next_are_scoped_to_the_nearest_weekend(self):
        with tempfile.TemporaryDirectory() as directory:
            queries, _ = self.make_queries(directory)
            schedule = asyncio.run(queries.upcoming_schedule())
            next_session = asyncio.run(queries.next_session())

        self.assertIn("Australian Grand Prix", schedule)
        self.assertNotIn("Old Grand Prix", schedule)
        self.assertIn("Practice 1", next_session)

    def test_refresh_forces_a_schedule_reload(self):
        with tempfile.TemporaryDirectory() as directory:
            queries, client = self.make_queries(directory)
            response = asyncio.run(queries.refresh())

        self.assertIn("Календарь обновлён", response)
        self.assertEqual(client.refresh_calls, 1)

    def test_failed_initial_refresh_is_reported_instead_of_empty_results(self):
        with tempfile.TemporaryDirectory() as directory:
            queries, client = self.make_queries(directory)
            client.schedule_error = HTTPError(
                "https://api.openf1.org/v1/sessions",
                401,
                "Unauthorized",
                {},
                None,
            )

            refresh = asyncio.run(queries.refresh())
            results = asyncio.run(queries.latest_results())

        self.assertIn("HTTP 401", refresh)
        self.assertIn("live-сессии", refresh)
        self.assertEqual(results, refresh)
        self.assertNotIn("нет завершившихся", results)
        self.assertEqual(client.refresh_calls, 1)

    def test_season_standings_show_drivers_and_teams(self):
        with tempfile.TemporaryDirectory() as directory:
            queries, client = self.make_queries(directory)
            drivers = asyncio.run(queries.season_standings("drivers"))
            constructors = asyncio.run(queries.season_standings("constructors"))

        self.assertIn("Личный зачёт пилотов", drivers)
        self.assertIn("George Russell", drivers)
        self.assertIn("Кубок конструкторов", constructors)
        self.assertIn("Mercedes — 190 очков", constructors)
        self.assertEqual(
            client.endpoint_calls,
            [
                ("championship_drivers", 3),
                ("drivers", 3),
                ("championship_teams", 3),
            ],
        )


if __name__ == "__main__":
    unittest.main()
