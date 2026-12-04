from __future__ import annotations

from collections.abc import Callable
from typing import Any


def _display(value: Any) -> str:
    if value is None:
        return "None"
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, float) and value != value:
        return "nan"
    return repr(value)


def _type_name(value: Any) -> str:
    if value is None:
        return "NoneType"
    return type(value).__name__


def _invalid_type(expected: str | int | list[str | int] | tuple[str | int, ...], got: Any, name: str | None = None) -> str:
    values = expected if isinstance(expected, (list, tuple)) else (expected,)
    expected_text = " or ".join(str(item) if isinstance(item, int) else f"'{item}'" for item in values)
    target = f" for '{name}'" if name else ""
    return f"Expected {expected_text}{target}, but got {_display(got)} ({_type_name(got)})"


ERROR_MESSAGES: dict[str, str | Callable[..., str]] = {
    "INVALID_TYPE": _invalid_type,
    "NUMBER_COMPARE": lambda name, expected, value: f"'{name}' must be {expected} {value}",
    "EMPTY_ARRAY": lambda name: f"'{name}' is an empty array",
    "EMPTY_FILTERED_ARRAY": lambda name, type_: f"There is no valid '{type_}' in the '{name}' array",
    "EMPTY_STRING": lambda name: f"'{name}' string must not be empty",
    "INVALID_KEY": lambda obj, key: f"'{key}' does not need to be provided in {obj}",
    "MISSING_KEY": lambda obj, key: f"'{key}' needs to be provided in {obj}",
    "DISABLED_OPTION": lambda option: f"DisTubeOptions.{option} is disabled",
    "ENABLED_OPTION": lambda option: f"DisTubeOptions.{option} is enabled",
    "NOT_SUPPORTED_URL": "This url is not supported",
    "NO_VALID_SONG": "'songs' array does not have any valid Song or url",
    "NO_RESULT": lambda query: f"Cannot find any song with this query ({query})",
    "NO_STREAM_URL": lambda song: f"No stream url attached ({song})",
    "EMPTY_PLAYLIST": "There is no valid video in the playlist",
    "CANNOT_RESOLVE_SONG": lambda value: f"Cannot resolve song ({value})",
    "NO_EXTRACTOR_PLUGIN": "No extractor plugin is configured",
    "NOT_SUPPORTED_SONG": lambda song: f"This song is not supported ({song})",
    "CANNOT_GET_STREAM_URL": lambda song: f"Cannot get stream URL ({song})",
    "NO_QUEUE": "There is no queue for this guild",
    "QUEUE_EXIST": "A queue already exists for this guild",
    "QUEUE_STOPPED": "The queue has been stopped",
    "PAUSED": "The queue is already paused",
    "RESUMED": "The queue is not paused",
    "NO_PREVIOUS": "There is no previous song",
    "NO_SONG_POSITION": "There is no song at this position",
    "NO_UP_NEXT": "There is no up next song",
    "NO_PLAYING_SONG": "There is no playing song",
    "NO_RELATED": "Cannot find a related song",
    "NSFW_DISABLED": "Age-restricted content is disabled by DisTubeOptions.nsfw",
    "DISCORD_AUDIO_UNAVAILABLE": "No supported Discord audio implementation is installed",
    "OPUS_NOT_LOADED": "The Discord Opus encoder is not loaded. Install the voice extra/PyNaCl or configure libopus",
    "FFMPEG_EXITED": "FFmpeg exited unexpectedly",
    "FFMPEG_NO_AUDIO": "FFmpeg produced no audio data",
}


class DisTubeError(Exception):
    """Error carrying the stable DisTube error code used by the TypeScript API."""

    def __init__(self, code: str, *args: Any) -> None:
        template = ERROR_MESSAGES.get(code)
        if template is None:
            message = str(args[0]) if args else code
        elif callable(template):
            message = template(*args)
        else:
            message = template
        self.error_code = code
        super().__init__(message)

    @property
    def code(self) -> str:
        return self.error_code

    @property
    def errorCode(self) -> str:  # noqa: N802 - compatibility alias
        return self.error_code

    def __repr__(self) -> str:
        return f"DisTubeError({self.code!r}, {str(self)!r})"
