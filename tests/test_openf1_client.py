import io
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

from f1_schedule.openf1_client import OpenF1Client


class OpenF1ClientTests(unittest.TestCase):
    @patch("f1_schedule.openf1_client.time.sleep")
    @patch("f1_schedule.openf1_client.urlopen")
    def test_retries_rate_limited_request(self, urlopen, sleep):
        rate_limit = HTTPError(
            "https://api.openf1.org/v1/sessions",
            429,
            "Too Many Requests",
            {"Retry-After": "1"},
            None,
        )
        urlopen.side_effect = [rate_limit, io.BytesIO(b'[{"session_key": 123}]')]

        payload = OpenF1Client()._get_sync("sessions", {"year": 2026})

        self.assertEqual(payload, [{"session_key": 123}])
        self.assertEqual(urlopen.call_count, 2)
        sleep.assert_called_once_with(1.0)


if __name__ == "__main__":
    unittest.main()
