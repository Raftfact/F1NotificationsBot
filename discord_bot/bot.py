import ssl

import aiohttp
import certifi
import discord
from discord import app_commands

from f1_schedule.queries import F1ScheduleQueries

from .commands import DiscordSlashCommands


class DiscordBot(discord.Client):
    def __init__(self, token: str, channel_id: int) -> None:
        tls_context = ssl.create_default_context(cafile=certifi.where())
        connector = aiohttp.TCPConnector(ssl=tls_context)
        super().__init__(intents=discord.Intents.none(), connector=connector)
        self.token = token
        self.channel_id = channel_id
        self.destination = f"discord:{channel_id}"
        self.tree = app_commands.CommandTree(self)
        self._slash_commands: DiscordSlashCommands | None = None

    def register_commands(self, queries: F1ScheduleQueries) -> None:
        self._slash_commands = DiscordSlashCommands(queries)
        self._slash_commands.register(self.tree)

    async def setup_hook(self) -> None:
        await self.tree.sync()

    async def send_message(self, message: str) -> None:
        channel = await self.fetch_channel(self.channel_id)
        if not isinstance(channel, discord.abc.Messageable):
            raise RuntimeError(f"Discord channel {self.channel_id} cannot receive messages")
        await channel.send(message)
