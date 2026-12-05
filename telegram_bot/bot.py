import asyncio
import json
import ssl
from urllib.request import Request, urlopen

import certifi


class TelegramBot:
    def __init__(self, token: str, chat_id: str) -> None:
        self.token = token
        self.chat_id = chat_id
        self.destination = f"telegram:{chat_id}"
        self.tls_context = ssl.create_default_context(cafile=certifi.where())

    async def send_message(self, message: str, *, mention_role: bool = False) -> None:
        await asyncio.to_thread(self._send_sync, message)

    def _send_sync(self, message: str) -> None:
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        body = json.dumps({"chat_id": self.chat_id, "text": message}).encode("utf-8")
        request = Request(url, data=body, headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=20, context=self.tls_context) as response:
            result = json.loads(response.read())
        if not result.get("ok"):
            raise RuntimeError(f"Telegram API rejected the message: {result!r}")
