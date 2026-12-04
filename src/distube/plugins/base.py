from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from ..enums import PluginType
from ..models import Playlist, Song


class Plugin(ABC):
    """Base class for asynchronous DisTube plugins."""

    type: PluginType
    distube: Any = None

    def init(self, distube: Any) -> None:
        self.distube = distube

    @abstractmethod
    async def get_related_songs(self, song: Song) -> list[Song]:
        raise NotImplementedError

    async def getRelatedSongs(self, song: Song) -> list[Song]:  # noqa: N802
        return await self.get_related_songs(song)


class ExtractorPlugin(Plugin):
    type = PluginType.EXTRACTOR

    @abstractmethod
    async def validate(self, url: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def resolve(self, url: str, **options: Any) -> Song | Playlist:
        raise NotImplementedError

    @abstractmethod
    async def search_song(self, query: str, **options: Any) -> Song | None:
        raise NotImplementedError

    @abstractmethod
    async def get_stream_url(self, song: Song) -> str:
        raise NotImplementedError

    async def searchSong(self, query: str, **options: Any) -> Song | None:  # noqa: N802
        return await self.search_song(query, **options)

    async def getStreamURL(self, song: Song) -> str:  # noqa: N802
        return await self.get_stream_url(song)


class InfoExtractorPlugin(Plugin):
    type = PluginType.INFO_EXTRACTOR

    @abstractmethod
    async def validate(self, url: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def resolve(self, url: str, **options: Any) -> Song | Playlist:
        raise NotImplementedError

    @abstractmethod
    async def create_search_query(self, song: Song) -> str:
        raise NotImplementedError

    async def createSearchQuery(self, song: Song) -> str:  # noqa: N802
        return await self.create_search_query(song)


class PlayableExtractorPlugin(Plugin):
    type = PluginType.PLAYABLE_EXTRACTOR

    @abstractmethod
    async def validate(self, url: str) -> bool:
        raise NotImplementedError

    @abstractmethod
    async def resolve(self, url: str, **options: Any) -> Song | Playlist:
        raise NotImplementedError

    @abstractmethod
    async def get_stream_url(self, song: Song) -> str:
        raise NotImplementedError

    async def getStreamURL(self, song: Song) -> str:  # noqa: N802
        return await self.get_stream_url(song)
