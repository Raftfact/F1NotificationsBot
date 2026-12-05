import unittest
from datetime import datetime, timezone

from f1_schedule.messages import (
    format_next_session,
    format_results,
    format_schedule,
    format_session_reminder,
)
from f1_schedule.parser import (
    parse_results,
    parse_sessions,
)


UTC = timezone.utc


def session_record(**overrides):
    record = {
        "session_key": 123,
        "meeting_key": 10,
        "session_name": "Practice 1",
        "date_start": "2026-03-06T01:30:00+00:00",
        "date_end": "2026-03-06T02:30:00+00:00",
        "location": "Melbourne",
        "country_name": "Australia",
        "is_cancelled": False,
    }
    return record | overrides


class EventParsingAndFormattingTests(unittest.TestCase):
    def test_schedule_parser_excludes_tests_and_cancelled_sessions(self):
        sessions = parse_sessions(
            [
                session_record(),
                session_record(session_key=124, session_name="Day 1"),
                session_record(session_key=125, is_cancelled=True),
            ],
            {10: "Australian Grand Prix"},
        )

        self.assertEqual([session.key for session in sessions], [123])
        self.assertEqual(sessions[0].meeting_name, "Australian Grand Prix")

    def test_schedule_parser_normalizes_time_to_utc(self):
        [session] = parse_sessions(
            [session_record(date_start="2026-03-06T04:30:00+03:00")]
        )

        self.assertEqual(session.starts_at, datetime(2026, 3, 6, 1, 30, tzinfo=UTC))

    def test_results_parser_matches_drivers_and_orders_positions(self):
        results = parse_results(
            [
                {"position": 2, "driver_number": 12, "gap_to_leader": [0.2, 0.3]},
                {"position": 1, "driver_number": 63, "gap_to_leader": 0},
            ],
            [
                {"driver_number": 12, "name_acronym": "ANT", "team_name": "Mercedes"},
                {"driver_number": 63, "name_acronym": "RUS", "team_name": "Mercedes"},
            ],
        )

        self.assertEqual([result.position for result in results], [1, 2])
        self.assertEqual(results[1].driver, "ANT")
        self.assertEqual(results[1].detail, "+0.300 с")

    def test_results_parser_preserves_lap_gap_and_retirement_status(self):
        results = parse_results(
            [
                {"position": 2, "driver_number": 12, "gap_to_leader": "+1 LAP"},
                {"position": 3, "driver_number": 16, "dnf": True},
            ],
            [
                {"driver_number": 12, "name_acronym": "ANT", "team_name": "Mercedes"},
                {"driver_number": 16, "name_acronym": "LEC", "team_name": "Ferrari"},
            ],
        )

        self.assertEqual(results[0].detail, "+1 LAP")
        self.assertEqual(results[1].detail, "DNF")

    def test_results_formatter_includes_session_title_and_classification(self):
        [session] = parse_sessions(
            [session_record(session_name="Qualifying")],
            {10: "Australian Grand Prix"},
        )
        results = parse_results(
            [{"position": 1, "driver_number": 63}],
            [{"driver_number": 63, "name_acronym": "RUS", "team_name": "Mercedes"}],
        )

        message = format_results(session, results)
        self.assertIn("Australian Grand Prix — Qualifying", message)
        self.assertIn("RUS (Mercedes) — Победитель", message)

    def test_schedule_reminder_and_next_session_display_moscow_time(self):
        [session] = parse_sessions(
            [session_record()],
            {10: "Australian Grand Prix"},
        )
        now = datetime(2026, 3, 6, 0, 30, tzinfo=UTC)

        self.assertIn("06.03 04:30 МСК", format_schedule(session.meeting_name, [session]))
        self.assertIn("06.03.2026 04:30 МСК", format_session_reminder(session))
        self.assertIn("06.03.2026 04:30 МСК", format_next_session(session, now))


if __name__ == "__main__":
    unittest.main()