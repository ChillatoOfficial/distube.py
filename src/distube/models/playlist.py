from __future__ import annotations

from typing import Any

from ..errors import DisTubeError
from ..utils import format_duration, is_member_instance
from .song import Song


class Playlist:
    """A non-empty collection of resolved songs."""

    def __init__(
        self,
        info: dict[str, Any],
        *,
        member: Any = None,
        metadata: Any = None,
    ) -> None:
        songs = info.get("songs")
        if not isinstance(songs, list) or not songs:
            raise DisTubeError("EMPTY_PLAYLIST")
        if not all(isinstance(song, Song) for song in songs):
            raise DisTubeError("INVALID_TYPE", "Array<Song>", songs, "Playlist.songs")
        self.source = str(info["source"]).lower()
        self.songs = songs
        self.id = info.get("id")
        self.name = info.get("name")
        self.url = info.get("url")
        self.thumbnail = info.get("thumbnail")
        self._member = None
        self._metadata = None
        self.member = member
        for song in self.songs:
            song.playlist = self
        self.metadata = metadata

    @property
    def duration(self) -> float | int:
        return sum(song.duration for song in self.songs)

    @property
    def formatted_duration(self) -> str:
        return format_duration(self.duration)

    @property
    def formattedDuration(self) -> str:  # noqa: N802
        return self.formatted_duration

    @property
    def member(self) -> Any:
        return self._member

    @member.setter
    def member(self, value: Any) -> None:
        if value is not None and not is_member_instance(value):
            return
        self._member = value
        for song in getattr(self, "songs", []):
            song.member = value

    @property
    def user(self) -> Any:
        return getattr(self.member, "user", None)

    @property
    def metadata(self) -> Any:
        return self._metadata

    @metadata.setter
    def metadata(self, value: Any) -> None:
        self._metadata = value
        for song in self.songs:
            song.metadata = value

    def __str__(self) -> str:
        return f"{self.name} ({len(self.songs)} songs)"
