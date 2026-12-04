from .compat import apply_dave_compat_patch

apply_dave_compat_patch()

from .core import DisTubeHandler, TaskQueue
from .distube import DisTube
from .enums import PluginType, RepeatMode
from .errors import DisTubeError
from .events import Events
from .managers import FilterManager, QueueManager, VoiceManager
from .models import Playlist, Queue, Song
from .options import DEFAULT_FILTERS, FFmpegOptions, Options, default_filters, defaultFilters
from .plugins import ExtractorPlugin, InfoExtractorPlugin, PlayableExtractorPlugin, Plugin, YtDlpPlugin
from .utils import (
    check_invalid_key,
    checkInvalidKey,
    format_duration,
    formatDuration,
    is_member_instance,
    is_object,
    is_url,
    isMemberInstance,
    isObject,
    isURL,
)

__version__ = "0.1.0"

__all__ = [
    "DEFAULT_FILTERS",
    "DisTube",
    "DisTubeError",
    "DisTubeHandler",
    "Events",
    "ExtractorPlugin",
    "FFmpegOptions",
    "FilterManager",
    "InfoExtractorPlugin",
    "Options",
    "PlayableExtractorPlugin",
    "Playlist",
    "Queue",
    "QueueManager",
    "Plugin",
    "PluginType",
    "RepeatMode",
    "Song",
    "TaskQueue",
    "VoiceManager",
    "YtDlpPlugin",
    "apply_dave_compat_patch",
    "check_invalid_key",
    "checkInvalidKey",
    "default_filters",
    "defaultFilters",
    "format_duration",
    "formatDuration",
    "is_member_instance",
    "is_object",
    "is_url",
    "isMemberInstance",
    "isObject",
    "isURL",
]
