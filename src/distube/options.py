from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .errors import DisTubeError

DEFAULT_FILTERS = {
    "3d": "apulsator=hz=0.125",
    "bassboost": "bass=g=10",
    "echo": "aecho=0.8:0.9:1000:0.3",
    "flanger": "flanger",
    "gate": "agate",
    "haas": "haas",
    "karaoke": "stereotools=mlev=0.1",
    "nightcore": "asetrate=48000*1.25,aresample=48000,bass=g=5",
    "reverse": "areverse",
    "vaporwave": "asetrate=48000*0.8,aresample=48000,atempo=1.1",
    "mcompand": "mcompand",
    "phaser": "aphaser",
    "tremolo": "tremolo",
    "surround": "surround",
    "earwax": "earwax",
}


def _default_ffmpeg_args() -> dict[str, dict[str, Any]]:
    return {"global": {}, "input": {}, "output": {}}


@dataclass(slots=True)
class FFmpegOptions:
    path: str = "ffmpeg"
    args: dict[str, dict[str, Any]] = field(default_factory=_default_ffmpeg_args)


class Options:
    """Validated immutable-shape options matching the TypeScript defaults."""

    _keys = {
        "plugins",
        "emit_new_song_only",
        "save_previous_songs",
        "custom_filters",
        "nsfw",
        "emit_add_song_when_creating_queue",
        "emit_add_list_when_creating_queue",
        "join_new_voice_channel",
        "ffmpeg",
    }
    _aliases = {
        "emitNewSongOnly": "emit_new_song_only",
        "savePreviousSongs": "save_previous_songs",
        "customFilters": "custom_filters",
        "emitAddSongWhenCreatingQueue": "emit_add_song_when_creating_queue",
        "emitAddListWhenCreatingQueue": "emit_add_list_when_creating_queue",
        "joinNewVoiceChannel": "join_new_voice_channel",
    }

    def __init__(self, options: dict[str, Any] | None = None, **kwargs: Any) -> None:
        if options is None:
            options = {}
        if not isinstance(options, dict):
            raise DisTubeError("INVALID_TYPE", "object", options, "DisTubeOptions")
        raw = {**options, **kwargs}
        normalized: dict[str, Any] = {}
        for key, value in raw.items():
            normalized[self._aliases.get(key, key)] = value
        invalid = next((key for key in normalized if key not in self._keys), None)
        if invalid:
            raise DisTubeError("INVALID_KEY", "DisTubeOptions", invalid)

        self.plugins = normalized.get("plugins", [])
        self.emit_new_song_only = normalized.get("emit_new_song_only", False)
        self.save_previous_songs = normalized.get("save_previous_songs", True)
        self.custom_filters = normalized.get("custom_filters")
        self.nsfw = normalized.get("nsfw", False)
        self.emit_add_song_when_creating_queue = normalized.get("emit_add_song_when_creating_queue", True)
        self.emit_add_list_when_creating_queue = normalized.get("emit_add_list_when_creating_queue", True)
        self.join_new_voice_channel = normalized.get("join_new_voice_channel", True)
        self.ffmpeg = self._parse_ffmpeg(normalized.get("ffmpeg"))
        self._validate()

    @staticmethod
    def _parse_ffmpeg(value: Any) -> FFmpegOptions:
        if value is None:
            return FFmpegOptions()
        if isinstance(value, FFmpegOptions):
            return value
        if not isinstance(value, dict):
            raise DisTubeError("INVALID_TYPE", "object", value, "DisTubeOptions.ffmpeg")
        invalid = next((key for key in value if key not in {"path", "args"}), None)
        if invalid:
            raise DisTubeError("INVALID_KEY", "DisTubeOptions.ffmpeg", invalid)
        path = value.get("path", "ffmpeg")
        if not isinstance(path, str):
            raise DisTubeError("INVALID_TYPE", "string", path, "DisTubeOptions.ffmpeg.path")
        args = _default_ffmpeg_args()
        supplied_args = value.get("args", {})
        if not isinstance(supplied_args, dict):
            raise DisTubeError("INVALID_TYPE", "object", supplied_args, "DisTubeOptions.ffmpeg.args")
        invalid_arg = next((key for key in supplied_args if key not in args), None)
        if invalid_arg:
            raise DisTubeError("INVALID_KEY", "DisTubeOptions.ffmpeg.args", invalid_arg)
        valid_arg_types = (str, int, float, bool, list, type(None))
        for scope, scope_args in supplied_args.items():
            if not isinstance(scope_args, dict):
                raise DisTubeError("INVALID_TYPE", "object", scope_args, f"DisTubeOptions.ffmpeg.{scope}")
            for key, arg in scope_args.items():
                if not isinstance(arg, valid_arg_types):
                    raise DisTubeError(
                        "INVALID_TYPE",
                        ["string", "number", "boolean", "Array", "null"],
                        arg,
                        f"DisTubeOptions.ffmpeg.{scope}.{key}",
                    )
            args[scope] = dict(scope_args)
        return FFmpegOptions(path=path, args=args)

    def _validate(self) -> None:
        if not isinstance(self.plugins, list):
            raise DisTubeError("INVALID_TYPE", "Array<Plugin>", self.plugins, "DisTubeOptions.plugins")
        for name in (
            "emit_new_song_only",
            "save_previous_songs",
            "nsfw",
            "emit_add_song_when_creating_queue",
            "emit_add_list_when_creating_queue",
            "join_new_voice_channel",
        ):
            value = getattr(self, name)
            if not isinstance(value, bool):
                raise DisTubeError("INVALID_TYPE", "boolean", value, f"DisTubeOptions.{name}")
        if self.custom_filters is not None and not isinstance(self.custom_filters, dict):
            raise DisTubeError("INVALID_TYPE", "object", self.custom_filters, "DisTubeOptions.custom_filters")

    emitNewSongOnly = property(lambda self: self.emit_new_song_only)
    savePreviousSongs = property(lambda self: self.save_previous_songs)
    customFilters = property(lambda self: self.custom_filters)
    emitAddSongWhenCreatingQueue = property(lambda self: self.emit_add_song_when_creating_queue)
    emitAddListWhenCreatingQueue = property(lambda self: self.emit_add_list_when_creating_queue)
    joinNewVoiceChannel = property(lambda self: self.join_new_voice_channel)


default_filters = DEFAULT_FILTERS
defaultFilters = DEFAULT_FILTERS
