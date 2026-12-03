import unittest

from discord_bot.bot import DiscordBot
from discord_bot.commands import DiscordSlashCommands


class FakeQueries:
    async def upcoming_schedule(self):
        return "schedule"

    async def next_session(self):
        return "next"

    async def latest_results(self, result_type="race"):
        return result_type

    async def season_standings(self, classification="drivers"):
        return classification

    async def refresh(self):
        return "refresh"


class DiscordCommandRegistrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_registers_discord_slash_commands_and_result_choices(self):
        bot = DiscordBot("unused", 123)
        try:
            DiscordSlashCommands(FakeQueries()).register(bot.tree)
            commands = {command.name for command in bot.tree.get_commands()}
            result = bot.tree.get_command("result").to_dict(bot.tree)
            standings = bot.tree.get_command("standings").to_dict(bot.tree)
        finally:
            await bot.close()

        self.assertEqual(
            commands,
            {"help", "schedule", "next", "result", "standings", "refresh"},
        )
        self.assertEqual(
            [choice["value"] for choice in result["options"][0]["choices"]],
            [
                "race",
                "qualifying",
                "sprint_qualifying",
                "sprint",
                "practice_1",
                "practice_2",
                "practice_3",
            ],
        )
        self.assertEqual(
            [choice["value"] for choice in standings["options"][0]["choices"]],
            ["drivers", "constructors"],
        )


if __name__ == "__main__":
    unittest.main()
