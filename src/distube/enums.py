from __future__ import annotations

from enum import Enum, IntEnum


class RepeatMode(IntEnum):
    """The repeat mode used by a future queue implementation."""

    DISABLED = 0
    SONG = 1
    QUEUE = 2


class PluginType(str, Enum):
    """Available DisTube plugin capabilities."""

    EXTRACTOR = "extractor"
    INFO_EXTRACTOR = "info-extractor"
    PLAYABLE_EXTRACTOR = "playable-extractor"
