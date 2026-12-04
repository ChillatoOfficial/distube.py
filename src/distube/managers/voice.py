from __future__ import annotations

from typing import Any

from ..voice.adapter import DiscordVoiceAdapter
from .base import GuildIdManager, resolve_guild_id


class VoiceManager(GuildIdManager[DiscordVoiceAdapter]):
    def create(self, channel: Any) -> DiscordVoiceAdapter:
        guild_id = resolve_guild_id(channel)
        existing = self.collection.get(guild_id)
        if existing is not None:
            existing.channel = channel
            return existing
        voice = DiscordVoiceAdapter(channel)
        self.add(guild_id, voice)
        return voice

    async def join(self, channel: Any) -> DiscordVoiceAdapter:
        voice = self.create(channel)
        return await voice.join(channel)

    async def leave(self, guild: Any) -> None:
        voice = self.get(guild)
        if voice is not None:
            await voice.leave()
            self.remove(guild)


DisTubeVoiceManager = VoiceManager
