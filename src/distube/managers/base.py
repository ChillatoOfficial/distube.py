from __future__ import annotations

from typing import Any, Generic, TypeVar

V = TypeVar("V")


def resolve_guild_id(value: Any) -> str:
    if isinstance(value, (str, int)):
        return str(value)
    guild = getattr(value, "guild", None)
    guild_id = getattr(value, "guild_id", None) or getattr(value, "guildId", None)
    candidate = guild_id or getattr(guild, "id", None) or getattr(value, "id", None)
    if candidate is None:
        raise ValueError("Cannot resolve guild id")
    return str(candidate)


class BaseManager(Generic[V]):
    def __init__(self, distube: Any) -> None:
        self.distube = distube
        self.collection: dict[str, V] = {}

    @property
    def size(self) -> int:
        return len(self.collection)


class GuildIdManager(BaseManager[V]):
    def add(self, guild: Any, data: V) -> GuildIdManager[V]:
        self.collection.setdefault(resolve_guild_id(guild), data)
        return self

    def get(self, guild: Any) -> V | None:
        return self.collection.get(resolve_guild_id(guild))

    def remove(self, guild: Any) -> bool:
        return self.collection.pop(resolve_guild_id(guild), None) is not None

    def has(self, guild: Any) -> bool:
        return resolve_guild_id(guild) in self.collection


resolveGuildId = resolve_guild_id
