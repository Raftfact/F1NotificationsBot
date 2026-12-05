import unittest
from unittest.mock import AsyncMock, Mock

import discord

from discord_bot.bot import DiscordBot


class DiscordMessageMentionTests(unittest.IsolatedAsyncioTestCase):
    def make_bot_and_channel(self):
        bot = DiscordBot("unused", 123, 456)
        channel = Mock(spec=discord.abc.Messageable)
        channel.send = AsyncMock()
        bot.fetch_channel = AsyncMock(return_value=channel)
        return bot, channel

    async def test_role_mention_is_limited_to_configured_role(self):
        bot, channel = self.make_bot_and_channel()

        await bot.send_message("Race reminder", mention_role=True)

        channel.send.assert_awaited_once()
        content = channel.send.await_args.args[0]
        allowed_mentions = channel.send.await_args.kwargs["allowed_mentions"]
        self.assertIn("<@&456>", content)
        self.assertEqual(allowed_mentions.to_dict()["roles"], [456])
        self.assertEqual(allowed_mentions.to_dict()["parse"], [])
        await bot.close()

    async def test_message_without_role_mention_does_not_allow_any_mentions(self):
        bot, channel = self.make_bot_and_channel()

        await bot.send_message("Manual notification")

        channel.send.assert_awaited_once()
        self.assertEqual(channel.send.await_args.args, ("Manual notification",))
        allowed_mentions = channel.send.await_args.kwargs["allowed_mentions"]
        self.assertEqual(allowed_mentions.to_dict()["parse"], [])
        self.assertNotIn("roles", allowed_mentions.to_dict())
        await bot.close()


if __name__ == "__main__":
    unittest.main()
