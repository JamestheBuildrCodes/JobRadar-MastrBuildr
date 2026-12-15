"""Telegram channel ingestion through the official MTProto API (Telethon) with a user-authorised session.
Public channels only; the account must be able to read them. Requires TELEGRAM_API_ID, TELEGRAM_API_HASH and TELEGRAM_SESSION
(a Telethon StringSession). Without them the connector reports itself unavailable instead of pretending to work."""
import asyncio
from datetime import timezone
from ..config import settings
from .base import Connector, ConnectorUnavailable, RawItem

def available() -> bool:
    return bool(settings.telegram_api_id and settings.telegram_api_hash and settings.telegram_session)

class TelegramConnector(Connector):
    kind = "telegram"
    def __init__(self, client_factory=None):
        self.client_factory = client_factory  # injectable for tests

    def fetch(self, source):
        if self.client_factory is None and not available():
            raise ConnectorUnavailable("Telegram ingestion is not configured on this server (API credentials and session required).")
        return asyncio.run(self._fetch(source))

    async def _fetch(self, source):
        handle = source.location.lstrip("@")
        cursor = int((source.config or {}).get("last_message_id", 0))
        if self.client_factory:
            client = self.client_factory()
        else:
            from telethon import TelegramClient  # optional dependency: pip install telethon
            from telethon.sessions import StringSession
            client = TelegramClient(StringSession(settings.telegram_session), settings.telegram_api_id, settings.telegram_api_hash)
        items = []
        async with client:
            async for m in client.iter_messages(handle, limit=60, min_id=cursor):
                if not getattr(m, "message", None):
                    continue
                items.append(RawItem(external_id=f"tg-{handle}-{m.id}", url=f"https://t.me/{handle}/{m.id}", title=m.message.split("\n")[0][:200],
                                     text=m.message, published_at=m.date.astimezone(timezone.utc) if m.date else None))
        if items:
            source.config = {**(source.config or {}), "last_message_id": max(int(i.external_id.rsplit("-", 1)[1]) for i in items)}
        return items
