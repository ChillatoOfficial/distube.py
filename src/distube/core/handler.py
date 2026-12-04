from __future__ import annotations

import asyncio
import inspect
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

from ..enums import PluginType
from ..errors import DisTubeError
from ..models import Playlist, Song
from ..utils import is_url


async def _call(obj: Any, snake: str, camel: str, *args: Any, **kwargs: Any) -> Any:
    method = getattr(obj, snake, None) or getattr(obj, camel)
    result = method(*args, **kwargs)
    return await result if inspect.isawaitable(result) else result


class DisTubeHandler:
    def __init__(self, distube: Any) -> None:
        self.distube = distube

    @property
    def plugins(self) -> list[Any]:
        return self.distube.plugins

    async def resolve(self, value: str | Song | Playlist, **options: Any) -> Song | Playlist:
        if isinstance(value, (Song, Playlist)):
            if "metadata" in options:
                value.metadata = options["metadata"]
            if "member" in options:
                value.member = options["member"]
            return value
        if not isinstance(value, str):
            raise DisTubeError("CANNOT_RESOLVE_SONG", value)
        if is_url(value):
            plugin = await self.get_plugin_from_url(value)
            if plugin is None:
                value = await self.follow_redirect_link(value)
                plugin = await self.get_plugin_from_url(value)
            if plugin is None:
                raise DisTubeError("NOT_SUPPORTED_URL")
            return await _call(plugin, "resolve", "resolve", value, **options)
        song = await self._search_song(value, options)
        if song is None:
            raise DisTubeError("NO_RESULT", value)
        return song

    async def get_plugin_from_url(self, url: str) -> Any | None:
        for plugin in self.plugins:
            try:
                if await _call(plugin, "validate", "validate", url):
                    return plugin
            except Exception as error:
                self.distube.debug(f"Plugin {plugin!r} validate failed: {error}")
        return None

    async def get_plugin_from_song(
        self, song: Song, types: tuple[PluginType, ...] | None = None, validate: bool = True
    ) -> Any | None:
        plugin = song.plugin
        if plugin is not None and (types is None or plugin.type in types):
            return plugin
        if not song.url:
            return None
        for candidate in self.plugins:
            if types is not None and candidate.type not in types:
                continue
            try:
                if not validate or await _call(candidate, "validate", "validate", song.url):
                    return candidate
            except Exception as error:
                self.distube.debug(f"Plugin {candidate!r} validate failed: {error}")
        return None

    _getPluginFromURL = get_plugin_from_url
    _getPluginFromSong = get_plugin_from_song

    async def _search_song(self, query: str, options: dict[str, Any], get_stream_url: bool = False) -> Song | None:
        for plugin in self.plugins:
            if plugin.type is not PluginType.EXTRACTOR:
                continue
            result = await _call(plugin, "search_song", "searchSong", query, **options)
            if result is not None:
                if get_stream_url and result.stream["play_from_source"]:
                    result.stream["url"] = await _call(plugin, "get_stream_url", "getStreamURL", result)
                return result
        if not any(plugin.type is PluginType.EXTRACTOR for plugin in self.plugins):
            raise DisTubeError("NO_EXTRACTOR_PLUGIN")
        return None

    async def attach_stream_info(self, song: Song) -> None:
        if song.stream["play_from_source"]:
            plugin = await self.get_plugin_from_song(
                song, (PluginType.EXTRACTOR, PluginType.PLAYABLE_EXTRACTOR)
            )
            if plugin is None:
                raise DisTubeError("NOT_SUPPORTED_SONG", str(song))
            # Extractors commonly return signed CDN URLs that expire. Refresh
            # immediately before every playback/restart instead of caching them.
            song.stream["url"] = await _call(plugin, "get_stream_url", "getStreamURL", song)
            if not song.stream["url"]:
                raise DisTubeError("CANNOT_GET_STREAM_URL", str(song))
            return
        alternate = song.stream.get("song")
        if alternate is not None:
            await self.attach_stream_info(alternate)
            return
        plugin = await self.get_plugin_from_song(song, (PluginType.INFO_EXTRACTOR,))
        if plugin is None:
            raise DisTubeError("NOT_SUPPORTED_SONG", str(song))
        query = await _call(plugin, "create_search_query", "createSearchQuery", song)
        alternate = await self._search_song(
            query, {"metadata": song.metadata, "member": song.member}, get_stream_url=True
        )
        if alternate is None:
            raise DisTubeError("NO_RESULT", query)
        song.stream["song"] = alternate

    attachStreamInfo = attach_stream_info

    async def follow_redirect_link(self, url: str, max_redirect: int = 5) -> str:
        def request() -> str:
            current = url
            for _ in range(max_redirect):
                try:
                    response = urlopen(Request(current, method="HEAD"), timeout=10)
                    next_url = response.geturl()
                except HTTPError as error:
                    location = error.headers.get("Location")
                    next_url = urljoin(current, location) if location else current
                except Exception:
                    return current
                if next_url == current:
                    return current
                current = next_url
            return current

        return await asyncio.to_thread(request)

    followRedirectLink = follow_redirect_link
