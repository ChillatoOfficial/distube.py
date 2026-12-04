from __future__ import annotations

from enum import Enum


class Events(str, Enum):
    ERROR = "error"
    ADD_LIST = "addList"
    ADD_SONG = "addSong"
    PLAY_SONG = "playSong"
    FINISH_SONG = "finishSong"
    EMPTY = "empty"
    FINISH = "finish"
    INIT_QUEUE = "initQueue"
    NO_RELATED = "noRelated"
    DISCONNECT = "disconnect"
    DELETE_QUEUE = "deleteQueue"
    FFMPEG_DEBUG = "ffmpegDebug"
    DEBUG = "debug"
