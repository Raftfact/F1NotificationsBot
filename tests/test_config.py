import unittest

from main import parse_discord_channel_id


class DiscordChannelIdTests(unittest.TestCase):
    def test_parses_numeric_channel_id(self):
        self.assertEqual(parse_discord_channel_id(" 123456789012345678 "), 123456789012345678)

    def test_rejects_non_numeric_channel_id_with_configuration_hint(self):
        with self.assertRaisesRegex(ValueError, "without brackets or quotes"):
            parse_discord_channel_id("[")

    def test_rejects_zero_channel_id(self):
        with self.assertRaisesRegex(ValueError, "greater than zero"):
            parse_discord_channel_id("0")


if __name__ == "__main__":
    unittest.main()
