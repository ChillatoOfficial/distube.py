from __future__ import annotations

import asyncio
import importlib
from typing import Any
from urllib.parse import urlparse

from ..models import Playlist, Song
from .base import ExtractorPlugin


class YtDlpPlugin(ExtractorPlugin):
    """Optional extractor backed by :mod:`yt_dlp`, imported only when first used."""

    def __init__(self, options: dict[str, Any] | None = None) -> None:
        self.options = dict(options or {})
        self._yt_dlp: Any = None

    def _module(self) -> Any:
        if self._yt_dlp is None:
            try:
                self._yt_dlp = importlib.import_module("yt_dlp")
            except ImportError as error:
                raise RuntimeError(
                    "YtDlpPlugin requires the optional dependency: "
                    "pip install 'distube-python[yt-dlp]'"
                ) from error
        return self._yt_dlp

    async def _extract(
        self,
        target: str,
        *,
        download: bool = False,
        extra_options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        def extract() -> dict[str, Any]:
            options = {
                "quiet": True,
                "no_warnings": True,
                **self.options,
                **(extra_options or {}),
            }
            with self._module().YoutubeDL(options) as ydl:
                result = ydl.extract_info(target, download=download)
            if not isinstance(result, dict):
                raise RuntimeError(f"yt-dlp returned no information for {target!r}")
            return result

        return await asyncio.to_thread(extract)

    async def validate(self, url: str) -> bool:
        if not isinstance(url, str):
            return False
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            return False

        def suitable() -> bool:
            module = self._module()
            generic = getattr(getattr(module, "extractor", None), "GenericIE", None)
            for extractor in module.gen_extractors():
                if extractor.suitable(url) and (generic is None or not isinstance(extractor, generic)):
                    return True
            return False

        return await asyncio.to_thread(suitable)

    async def resolve(self, url: str, **options: Any) -> Song | Playlist:
        return self._to_result(await self._extract(url), fallback_url=url, **options)

    async def search_song(self, query: str, **options: Any) -> Song | None:
        info = await self._extract(f"ytsearch1:{query}")
        entries = self._entries(info)
        if not entries:
            return None
        return self._to_song(entries[0], **options)

    async def get_stream_url(self, song: Song) -> str:
        info = await self._extract(
            song.url or song.id,
            extra_options={
                "format": "bestaudio/best",
                "noplaylist": True,
            },
        )
        entries = self._entries(info)
        if entries:
            info = entries[0]

        candidates = [
            item
            for item in (info.get("requested_formats") or info.get("formats") or [])
            if item.get("url") and item.get("acodec") not in {None, "none"}
        ]
        stream_url = None
        if candidates:
            audio_only = [item for item in candidates if item.get("vcodec") == "none"]
            pool = audio_only or candidates
            best = max(
                pool,
                key=lambda item: (
                    item.get("abr") or 0,
                    item.get("tbr") or 0,
                    item.get("asr") or 0,
                ),
            )
            stream_url = best["url"]
        elif info.get("url") and info.get("acodec") not in {None, "none"}:
            stream_url = info["url"]
        if not stream_url:
            raise RuntimeError(f"yt-dlp could not obtain an audio stream URL for {song}")
        return str(stream_url)

    async def get_related_songs(self, song: Song) -> list[Song]:
        info = await self._extract(f"ytsearch10:{song.name or song.url or song.id}")
        related: list[Song] = []
        for entry in self._entries(info):
            if str(entry.get("id")) != song.id:
                related.append(
                    self._to_song(entry, member=song.member, metadata=song.metadata)
                )
        return related

    @staticmethod
    def _entries(info: dict[str, Any]) -> list[dict[str, Any]]:
        return [entry for entry in (info.get("entries") or []) if isinstance(entry, dict)]

    def _to_result(self, info: dict[str, Any], *, fallback_url: str, **options: Any) -> Song | Playlist:
        entries = self._entries(info)
        if entries:
            songs = [self._to_song(entry, **options) for entry in entries]
            return Playlist(
                {
                    "source": "yt-dlp",
                    "id": info.get("id"),
                    "name": info.get("title") or info.get("playlist_title"),
                    "url": info.get("webpage_url") or info.get("original_url") or fallback_url,
                    "thumbnail": info.get("thumbnail"),
                    "songs": songs,
                },
                member=options.get("member"),
                metadata=options.get("metadata"),
            )
        return self._to_song(info, fallback_url=fallback_url, **options)

    def _to_song(self, info: dict[str, Any], *, fallback_url: str | None = None, **options: Any) -> Song:
        identifier = info.get("id") or info.get("display_id") or fallback_url
        webpage_url = info.get("webpage_url") or info.get("original_url")
        if not webpage_url and info.get("extractor_key") == "Youtube" and info.get("id"):
            webpage_url = f"https://www.youtube.com/watch?v={info['id']}"
        return Song(
            {
                "source": info.get("extractor_key") or info.get("extractor") or "yt-dlp",
                "id": identifier,
                "name": info.get("title") or info.get("fulltitle"),
                "duration": info.get("duration"),
                "is_live": info.get("is_live") or info.get("live_status") == "is_live",
                "url": webpage_url or fallback_url or info.get("url"),
                "thumbnail": info.get("thumbnail"),
                "views": info.get("view_count"),
                "likes": info.get("like_count"),
                "uploader": {
                    "name": info.get("uploader") or info.get("channel"),
                    "url": info.get("uploader_url") or info.get("channel_url"),
                },
                "age_restricted": bool((info.get("age_limit") or 0) >= 18),
                "play_from_source": True,
                "plugin": self,
            },
            member=options.get("member"),
            metadata=options.get("metadata"),
        )
