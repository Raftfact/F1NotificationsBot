import ssl

import aiohttp
import certifi
import discord
from discord import app_commands

from f1_schedule.queries import F1ScheduleQueries

from .commands import DiscordSlashCommands


class DiscordBot(discord.Client):
    def __init__(self, token: str, channel_id: int, role_id: int | None = None) -> None:
        tls_context = ssl.create_default_context(cafile=certifi.where())
        connector = aiohttp.TCPConnector(ssl=tls_context)
        super().__init__(intents=discord.Intents.none(), connector=connector)
        self.token = token
        self.channel_id = channel_id
        self.role_id = role_id
        self.destination = f"discord:{channel_id}"
        self.tree = app_commands.CommandTree(self)
        self._slash_commands: DiscordSlashCommands | None = None

    def register_commands(self, queries: F1ScheduleQueries) -> None:
        self._slash_commands = DiscordSlashCommands(queries)
        self._slash_commands.register(self.tree)

    async def setup_hook(self) -> None:
        await self.tree.sync()

    async def send_message(self, message: str, *, mention_role: bool = False) -> None:
        channel = await self.fetch_channel(self.channel_id)
        if not isinstance(channel, discord.abc.Messageable):
            raise RuntimeError(f"Discord channel {self.channel_id} cannot receive messages")
        if mention_role:
            if self.role_id is None:
                raise RuntimeError("DISCORD_ROLE_ID is required to mention the notification role")
            content = f"<@&{self.role_id}>\n{message}"
            allowed_roles = [discord.Object(id=self.role_id)]
        else:
            content = message
            allowed_roles = False
        allowed_mentions = discord.AllowedMentions(
            everyone=False,
            users=False,
            roles=allowed_roles,
            replied_user=False,
        )
        await channel.send(content, allowed_mentions=allowed_mentions)
