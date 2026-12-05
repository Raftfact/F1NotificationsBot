import asyncio
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from f1_schedule.scheduler import F1ScheduleWatcher
from f1_schedule.storage import NotificationStore


UTC = timezone.utc


def session_record(key, name, starts_at, ends_at, meeting_key=10):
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
    def __init__(self, sessions, results=None, drivers=None):
        self.sessions = sessions
        self.results = results or []
        self.drivers = drivers or []
        self.result_session_keys = []

    async def sessions_and_meetings(self, year):
        return self.sessions, {10: "Australian Grand Prix"}

    async def results_for(self, session_key):
        self.result_session_keys.append(session_key)
        return self.results, self.drivers


class FakeSender:
    def __init__(self, destination):
        self.destination = destination
        self.messages = []
        self.role_mentions = []

    async def send_message(self, message, *, mention_role=False):
        self.messages.append(message)
        self.role_mentions.append(mention_role)


class ScheduleWatcherTests(unittest.TestCase):
    def make_watcher(self, client, directory):
        senders = [FakeSender("discord:1"), FakeSender("telegram:chat")]
        watcher = F1ScheduleWatcher(
            client=client,
            store=NotificationStore(Path(directory) / "notifications.sqlite3"),
            senders=senders,
        )
        return watcher, senders

    def test_sends_weekend_schedule_before_first_practice_and_one_hour_reminder(self):
        now = datetime(2026, 3, 5, 0, tzinfo=UTC)
        sessions = [
            session_record(1, "Practice 1", now + timedelta(hours=23), now + timedelta(hours=24)),
            session_record(2, "Practice 2", now + timedelta(hours=28), now + timedelta(hours=29)),
            session_record(3, "Qualifying", now + timedelta(minutes=30), now + timedelta(hours=1)),
            session_record(5, "Practice 3", now + timedelta(minutes=35), now + timedelta(hours=1, minutes=5)),
            session_record(6, "Sprint Qualifying", now + timedelta(minutes=40), now + timedelta(hours=1, minutes=10)),
            session_record(4, "Race", now + timedelta(days=2), now + timedelta(days=2, hours=2)),
        ]
        client = FakeClient(sessions)

        with tempfile.TemporaryDirectory() as directory:
            watcher, senders = self.make_watcher(client, directory)
            asyncio.run(watcher.run_once(now))

        for sender in senders:
            self.assertEqual(len(sender.messages), 4)
            self.assertIn("Расписание: Australian Grand Prix", sender.messages[0])
            self.assertIn("Practice 2", sender.messages[0])
            self.assertIn("Через час: Qualifying", sender.messages[1])
            self.assertEqual(sender.role_mentions, [True, True, False, False])

    def test_sends_qualifying_sprint_and_race_results_but_not_practice(self):
        now = datetime(2026, 3, 7, 7, tzinfo=UTC)
        sessions = [
            session_record(1, "Practice 3", now - timedelta(hours=1), now - timedelta(minutes=20)),
            session_record(2, "Qualifying", now - timedelta(hours=1), now - timedelta(minutes=20)),
            session_record(3, "Sprint", now - timedelta(hours=1), now - timedelta(minutes=20)),
            session_record(4, "Race", now - timedelta(hours=1), now - timedelta(minutes=20)),
            session_record(5, "Sprint Qualifying", now - timedelta(hours=1), now - timedelta(minutes=20)),
        ]
        client = FakeClient(
            sessions,
            results=[{"position": 1, "driver_number": 63, "gap_to_leader": 0}],
            drivers=[{"driver_number": 63, "name_acronym": "RUS", "team_name": "Mercedes"}],
        )

        with tempfile.TemporaryDirectory() as directory:
            watcher, senders = self.make_watcher(client, directory)
            asyncio.run(watcher.run_once(now))

        self.assertEqual(client.result_session_keys, [2, 3, 4, 5])
        self.assertEqual(len(senders[0].messages), 4)
        self.assertIn("Результаты: Australian Grand Prix — Qualifying", senders[0].messages[0])
        self.assertEqual(senders[0].role_mentions, [True, True, True, False])

    def test_waits_until_results_delay_has_elapsed(self):
        now = datetime(2026, 3, 7, 7, tzinfo=UTC)
        client = FakeClient(
            [session_record(2, "Race", now - timedelta(hours=1), now - timedelta(minutes=10))],
            results=[{"position": 1, "driver_number": 63}],
            drivers=[{"driver_number": 63, "name_acronym": "RUS", "team_name": "Mercedes"}],
        )

        with tempfile.TemporaryDirectory() as directory:
            watcher, senders = self.make_watcher(client, directory)
            asyncio.run(watcher.run_once(now))

        self.assertEqual(client.result_session_keys, [])
        self.assertEqual(senders[0].messages, [])


if __name__ == "__main__":
    unittest.main()