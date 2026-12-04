from __future__ import annotations

import math
import random
from typing import Any

from ..core.task_queue import TaskQueue
from ..enums import RepeatMode
from ..errors import DisTubeError
from ..events import Events
from ..utils import format_duration
from .song import Song


class Queue:
    def __init__(self, distube: Any, voice: Any, text_channel: Any = None) -> None:
        from ..managers.filter import FilterManager

        self.distube = distube
        self.voice = voice
        self.id = voice.id
        self.songs: list[Song] = []
        self.previous_songs: list[Song] = []
        self.stopped = False
        self.playing = False
        self.paused = False
        self.repeat_mode = RepeatMode.DISABLED
        self.autoplay = False
        self.text_channel = text_channel
        self._begin_time = 0.0
        self._manual_update = False
        self._task_queue = TaskQueue()
        self._generation = 0
        self._voice_listeners: dict[str, Any] = {}
        self.filters = FilterManager(self)
        args = distube.options.ffmpeg.args
        self.ffmpeg_args = {scope: dict(args[scope]) for scope in ("global", "input", "output")}
        self.volume = 50

    @property
    def previousSongs(self) -> list[Song]:  # noqa: N802
        return self.previous_songs

    @property
    def repeatMode(self) -> RepeatMode:  # noqa: N802
        return self.repeat_mode

    @repeatMode.setter
    def repeatMode(self, value: RepeatMode) -> None:  # noqa: N802
        self.repeat_mode = value

    @property
    def current_time(self) -> float:
        return self.voice.playback_time

    currentTime = property(lambda self: self.current_time)
    duration = property(lambda self: sum(song.duration for song in self.songs))
    formatted_duration = property(lambda self: format_duration(self.duration))
    formattedDuration = property(lambda self: self.formatted_duration)
    formatted_current_time = property(lambda self: format_duration(self.current_time))
    formattedCurrentTime = property(lambda self: self.formatted_current_time)
    volume = property(lambda self: self.voice.volume, lambda self, value: setattr(self.voice, "volume", value))
    ffmpegArgs = property(lambda self: self.ffmpeg_args)
    _beginTime = property(lambda self: self._begin_time, lambda self, value: setattr(self, "_begin_time", value))
    _manualUpdate = property(lambda self: self._manual_update, lambda self, value: setattr(self, "_manual_update", value))
    _taskQueue = property(lambda self: self._task_queue)
    textChannel = property(lambda self: self.text_channel, lambda self, value: setattr(self, "text_channel", value))
    voiceChannel = property(lambda self: self.voice.channel)

    def add_to_queue(self, song: Song | list[Song], position: int = 0) -> Queue:
        if self.stopped:
            raise DisTubeError("QUEUE_STOPPED")
        values = song if isinstance(song, list) else [song]
        if not values or not all(isinstance(value, Song) for value in values):
            raise DisTubeError("INVALID_TYPE", ["Song", "Array<Song>"], song, "song")
        if isinstance(position, bool) or not isinstance(position, int):
            raise DisTubeError("INVALID_TYPE", "integer", position, "position")
        if position <= 0:
            self.songs.extend(values)
        else:
            self.songs[position:position] = values
        return self

    addToQueue = add_to_queue
    isPlaying = lambda self: self.playing
    isPaused = lambda self: self.paused

    async def pause(self) -> Queue:
        await self._task_queue.queuing()
        try:
            if self.paused:
                raise DisTubeError("PAUSED")
            self.paused = True
            self.voice.pause()
            return self
        finally:
            self._task_queue.resolve()

    async def resume(self) -> Queue:
        await self._task_queue.queuing()
        try:
            if not self.paused:
                raise DisTubeError("RESUMED")
            self.paused = False
            self.voice.unpause()
            return self
        finally:
            self._task_queue.resolve()

    def set_volume(self, percent: float) -> Queue:
        self.volume = percent
        return self

    setVolume = set_volume

    def _stop_for_update(self) -> None:
        self._manual_update = True
        self._generation += 1
        self.voice.stop()

    async def _restart_current(self, emit_play_song: bool = True) -> None:
        """Replace the current stream while the caller owns the queue task gate."""
        if self.stopped:
            raise DisTubeError("QUEUE_STOPPED")
        self._stop_for_update()
        try:
            await self.play(emit_play_song)
        finally:
            self._manual_update = False

    async def skip(self, options: dict[str, Any] | None = None) -> Song:
        return await self.jump(1, options)

    async def previous(self) -> Song:
        await self._task_queue.queuing()
        try:
            if not self.distube.options.save_previous_songs:
                raise DisTubeError("DISABLED_OPTION", "savePreviousSongs")
            if not self.previous_songs and self.repeat_mode != RepeatMode.QUEUE:
                raise DisTubeError("NO_PREVIOUS")
            if self.previous_songs:
                song = self.previous_songs.pop()
                self.songs.insert(0, song)
            else:
                if not self.songs:
                    raise DisTubeError("NO_PREVIOUS")
                self.songs.insert(0, self.songs.pop())
                song = self.songs[0]
            await self._restart_current()
            return song
        finally:
            self._task_queue.resolve()

    async def shuffle(self) -> Queue:
        await self._task_queue.queuing()
        try:
            if len(self.songs) > 2:
                tail = self.songs[1:]
                random.shuffle(tail)
                self.songs[1:] = tail
            return self
        finally:
            self._task_queue.resolve()

    async def _jump_unlocked(self, position: int, options: dict[str, Any] | None = None) -> Song:
        if isinstance(position, bool) or not isinstance(position, int) or position == 0:
            raise DisTubeError("NO_SONG_POSITION")
        if position > 0:
            if position >= len(self.songs):
                if self.autoplay:
                    await self._add_related_song()
                else:
                    raise DisTubeError("NO_UP_NEXT")
            skipped = self.songs[:position]
            del self.songs[:position]
            if (options or {}).get("requeue"):
                self.songs.extend(skipped)
            elif self.distube.options.save_previous_songs:
                self.previous_songs.extend(skipped)
        else:
            if not self.distube.options.save_previous_songs or -position > len(self.previous_songs):
                raise DisTubeError("NO_SONG_POSITION")
            skipped = self.previous_songs[position:]
            del self.previous_songs[position:]
            self.songs[0:0] = skipped
        await self._restart_current()
        return self.songs[0]

    async def jump(self, position: int, options: dict[str, Any] | None = None) -> Song:
        await self._task_queue.queuing()
        try:
            return await self._jump_unlocked(position, options)
        finally:
            self._task_queue.resolve()

    def set_repeat_mode(self, mode: RepeatMode | int | None = None) -> RepeatMode:
        try:
            value = RepeatMode((self.repeat_mode + 1) % 3) if mode is None else RepeatMode(mode)
        except ValueError as error:
            raise DisTubeError("INVALID_TYPE", "RepeatMode", mode, "mode") from error
        self.repeat_mode = RepeatMode.DISABLED if value == self.repeat_mode and mode is not None else value
        return self.repeat_mode

    setRepeatMode = set_repeat_mode

    async def seek(self, time: float) -> Queue:
        if (
            isinstance(time, bool)
            or not isinstance(time, (int, float))
            or not math.isfinite(time)
            or time < 0
        ):
            raise DisTubeError("NUMBER_COMPARE", "time", "a finite number bigger or equal to", 0)
        await self._task_queue.queuing()
        try:
            self._begin_time = float(time)
            await self._restart_current(False)
            return self
        finally:
            self._task_queue.resolve()

    async def _add_related_song(self, song: Song | None = None) -> Song:
        current = song or (self.songs[0] if self.songs else None)
        if current is None:
            raise DisTubeError("NO_PLAYING_SONG")
        plugin = await self.distube.handler.get_plugin_from_song(current)
        related = await plugin.get_related_songs(current) if plugin else []
        if not related and not current.stream.get("play_from_source"):
            alternate = current.stream.get("song")
            if alternate is not None:
                alternate_plugin = await self.distube.handler.get_plugin_from_song(alternate)
                if alternate_plugin is not None:
                    related = await alternate_plugin.get_related_songs(alternate)
        previous_ids = {value.id for value in self.previous_songs if value.id}
        if current.id:
            previous_ids.add(current.id)
        related = [value for value in related if not value.id or value.id not in previous_ids]
        if not related:
            raise DisTubeError("NO_RELATED")
        related[0].metadata = current.metadata
        related[0].member = current.member
        self.add_to_queue(related[0])
        return related[0]

    async def add_related_song(self, song: Song | None = None) -> Song:
        await self._task_queue.queuing()
        try:
            return await self._add_related_song(song)
        finally:
            self._task_queue.resolve()

    addRelatedSong = add_related_song

    async def stop(self) -> None:
        await self._task_queue.queuing()
        try:
            self._generation += 1
            self.voice.stop()
            await self.remove_voice()
        finally:
            self._task_queue.resolve()

    async def remove_voice(self) -> None:
        if self.stopped:
            return
        self.remove()
        try:
            await self.voice.leave()
        except Exception as error:
            self.distube.emit_error(error, self)

    def remove(self) -> None:
        if self.stopped:
            return
        self.playing = False
        self.paused = True
        self.stopped = True
        self._generation += 1
        self.songs.clear()
        self.previous_songs.clear()
        for event, callback in self._voice_listeners.items():
            self.voice.off(event, callback)
        self._voice_listeners.clear()
        self.distube.queues.remove(self.id)
        if self.distube.voices.get(self.id) is self.voice:
            self.distube.voices.remove(self.id)
        self.distube.emit(Events.DELETE_QUEUE, self)

    def toggle_autoplay(self) -> bool:
        self.autoplay = not self.autoplay
        return self.autoplay

    toggleAutoplay = toggle_autoplay

    async def play(self, emit_play_song: bool = True) -> None:
        if self.stopped:
            raise DisTubeError("QUEUE_STOPPED")
        await self.distube.queues.play_song(self, emit_play_song)
