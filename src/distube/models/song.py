from __future__ import annotations

from typing import TYPE_CHECKING, Any

from ..errors import DisTubeError
from ..utils import format_duration, is_member_instance

if TYPE_CHECKING:
    from .playlist import Playlist


class Song:
    """A resolved song, closely mirroring DisTube's TypeScript data model."""

    def __init__(
        self,
        info: dict[str, Any],
        *,
        member: Any = None,
        metadata: Any = None,
    ) -> None:
        self.source = str(info["source"]).lower()
        raw_id = info.get("id")
        self.id = "" if raw_id is None else str(raw_id)
        self.name = info.get("name")
        self.is_live = info.get("is_live", info.get("isLive"))
        self.duration = 0 if self.is_live or not info.get("duration") else info["duration"]
        self.formatted_duration = "Live" if self.is_live else format_duration(self.duration)
        self.url = info.get("url")
        self.thumbnail = info.get("thumbnail")
        self.views = info.get("views")
        self.likes = info.get("likes")
        self.dislikes = info.get("dislikes")
        self.reposts = info.get("reposts")
        self.uploader = dict(info.get("uploader") or {})
        self.age_restricted = info.get("age_restricted", info.get("ageRestricted"))
        play_from_source = info.get("play_from_source", info.get("playFromSource"))
        self.stream: dict[str, Any] = {
            "play_from_source": bool(play_from_source),
            "playFromSource": bool(play_from_source),
        }
        if info.get("stream_url", info.get("streamURL")):
            self.stream["url"] = info.get("stream_url", info.get("streamURL"))
        self.plugin = info.get("plugin")
        self._metadata = metadata
        self._member = member if is_member_instance(member) else None
        self._playlist: Playlist | None = None

    @property
    def playlist(self) -> Playlist | None:
        return self._playlist

    @playlist.setter
    def playlist(self, value: Playlist) -> None:
        from .playlist import Playlist

        if not isinstance(value, Playlist):
            raise DisTubeError("INVALID_TYPE", "Playlist", value, "Song#playlist")
        self._playlist = value
        self.member = value.member

    @property
    def member(self) -> Any:
        return self._member

    @member.setter
    def member(self, value: Any) -> None:
        if value is None or is_member_instance(value):
            self._member = value

    @property
    def user(self) -> Any:
        return getattr(self.member, "user", None)

    @property
    def metadata(self) -> Any:
        return self._metadata

    @metadata.setter
    def metadata(self, value: Any) -> None:
        self._metadata = value

    @property
    def isLive(self) -> bool | None:  # noqa: N802
        return self.is_live

    @property
    def formattedDuration(self) -> str:  # noqa: N802
        return self.formatted_duration

    @property
    def ageRestricted(self) -> bool | None:  # noqa: N802
        return self.age_restricted

    def __str__(self) -> str:
        return self.name or self.url or self.id or "Unknown"
