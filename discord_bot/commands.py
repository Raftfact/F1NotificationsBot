from collections.abc import Awaitable, Callable

import discord
from discord import app_commands

from f1_schedule.queries import F1ScheduleQueries


class DiscordSlashCommands:
    def __init__(self, queries: F1ScheduleQueries) -> None:
        self.queries = queries

    def register(self, tree: app_commands.CommandTree) -> None:
        tree.add_command(
            app_commands.Command(
                name="help",
                description="Показать список команд",
                callback=self.help,
            )
        )
        tree.add_command(
            app_commands.Command(
                name="schedule",
                description="Показать расписание ближайшего Гран-при",
                callback=self.schedule,
            )
        )
        tree.add_command(
            app_commands.Command(
                name="next",
                description="Показать следующую сессию",
                callback=self.next_session,
            )
        )
        tree.add_command(
            app_commands.Command(
                name="result",
                description="Показать результаты последней завершившейся сессии",
                callback=self.result,
            )
        )
        tree.add_command(
            app_commands.Command(
                name="refresh",
                description="Принудительно обновить календарь",
                callback=self.refresh,
            )
        )
        tree.add_command(
            app_commands.Command(
                name="standings",
                description="Показать сезонный личный или командный зачёт",
                callback=self.standings,
            )
        )

    async def help(self, interaction: discord.Interaction) -> None:
        text = (
            "🏎️ Команды F1-бота:\n"
            "/schedule — расписание ближайшего Гран-при\n"
            "/next — следующая сессия\n"
            "/result — результаты последней сессии, по умолчанию гонки\n"
            "/standings — личный или командный зачёт текущего сезона\n"
            "/refresh — принудительно обновить календарь"
        )
        await interaction.response.send_message(text)

    async def schedule(self, interaction: discord.Interaction) -> None:
        await self._reply(interaction, self.queries.upcoming_schedule)

    async def next_session(self, interaction: discord.Interaction) -> None:
        await self._reply(interaction, self.queries.next_session)

    @app_commands.choices(
        event=[
            app_commands.Choice(name="Гонка", value="race"),
            app_commands.Choice(name="Квалификация", value="qualifying"),
            app_commands.Choice(name="Квалификация спринта", value="sprint_qualifying"),
            app_commands.Choice(name="Спринт", value="sprint"),
            app_commands.Choice(name="Практика 1", value="practice_1"),
            app_commands.Choice(name="Практика 2", value="practice_2"),
            app_commands.Choice(name="Практика 3", value="practice_3"),
        ]
    )
    async def result(
        self,
        interaction: discord.Interaction,
        event: str = "race",
    ) -> None:
        await self._reply(
            interaction,
            lambda: self.queries.latest_results(event),
        )

    async def refresh(self, interaction: discord.Interaction) -> None:
        await self._reply(interaction, self.queries.refresh)

    @app_commands.choices(
        classification=[
            app_commands.Choice(name="Пилоты", value="drivers"),
            app_commands.Choice(name="Конструкторы", value="constructors"),
        ]
    )
    async def standings(
        self,
        interaction: discord.Interaction,
        classification: str = "drivers",
    ) -> None:
        await self._reply(
            interaction,
            lambda: self.queries.season_standings(classification),
        )

    async def _reply(
        self,
        interaction: discord.Interaction,
        response: Callable[[], Awaitable[str]],
    ) -> None:
        await interaction.response.defer()
        await interaction.followup.send(await response())

