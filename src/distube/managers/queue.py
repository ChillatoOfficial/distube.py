from __future__ import annotations

import asyncio
from typing import Any

from ..enums import RepeatMode
from ..errors import DisTubeError
from ..events import Events
from ..models.queue import Queue
from .base import GuildIdManager


class QueueManager(GuildIdManager[Queue]):
    async def create(self, channel: Any, text_channel: Any = None) -> Queue:
        if self.has(channel):
            raise DisTubeError("QUEUE_EXIST")
        voice = await self.distube.voices.join(channel)
        queue = Queue(self.distube, voice, text_channel)
        self.add(queue.id, queue)
        queue._voice_listeners = {
            "finish": lambda: self._schedule_finish(queue),
            "error": lambda error: self._schedule_error(queue, error),
            "disconnect": lambda error=None: self._handle_disconnect(queue, error),
            "debug": lambda message: self.distube.emit(Events.FFMPEG_DEBUG, message),
        }
        for event, callback in queue._voice_listeners.items():
            voice.on(event, callback)
        self.distube.emit(Events.INIT_QUEUE, queue)
        return queue

    def _schedule_finish(self, queue: Queue) -> None:
        generation = queue._generation
        asyncio.create_task(self._guarded_finish(queue, generation))

    async def _guarded_finish(self, queue: Queue, generation: int) -> None:
        await queue._task_queue.queuing()
        try:
            if queue.stopped or generation != queue._generation:
                return
            if queue._manual_update:
                queue._manual_update = False
                return
            # Consume this generation before processing so duplicate callbacks
            # for the same source cannot advance the queue twice.
            queue._generation += 1
            await self._handle_song_finish_unlocked(queue)
        finally:
            queue._task_queue.resolve()

    def _schedule_error(self, queue: Queue, error: Exception) -> None:
        generation = queue._generation
        asyncio.create_task(self._guarded_error(queue, generation, error))

    async def _guarded_error(self, queue: Queue, generation: int, error: Exception) -> None:
        if queue.stopped or generation != queue._generation:
            return
        await queue._task_queue.queuing()
        try:
            if not queue.stopped and generation == queue._generation:
                await self._handle_playing_error(queue, error)
        finally:
            queue._task_queue.resolve()

    def _handle_disconnect(self, queue: Queue, error: Exception | None) -> None:
        queue.remove()
        self.distube.emit(Events.DISCONNECT, queue)
        if error:
            self.distube.emit_error(error, queue, queue.songs[0] if queue.songs else None)

    async def _handle_song_finish_unlocked(self, queue: Queue) -> None:
        if queue.stopped:
            return
        song = queue.songs[0] if queue.songs else None
        if song is None:
            await queue.remove_voice()
            return
        self.distube.emit(Events.FINISH_SONG, queue, song)
        if queue.repeat_mode == RepeatMode.QUEUE:
            queue.songs.append(song)
        if queue.repeat_mode != RepeatMode.SONG:
            finished = queue.songs.pop(0)
            if queue.distube.options.save_previous_songs:
                queue.previous_songs.append(finished)
        if not queue.songs and queue.autoplay:
            try:
                await queue._add_related_song(song)
            except Exception as error:
                self.distube.emit(Events.NO_RELATED, queue, error)
        if not queue.songs:
            if not queue.autoplay:
                self.distube.emit(Events.FINISH, queue)
            await queue.remove_voice()
            return
        await self.play_song(queue, not self.distube.options.emit_new_song_only or queue.songs[0] is not song)

    async def handle_song_finish(self, queue: Queue) -> None:
        await queue._task_queue.queuing()
        try:
            await self._handle_song_finish_unlocked(queue)
        finally:
            queue._task_queue.resolve()

    handleSongFinish = handle_song_finish

    async def _handle_playing_error(self, queue: Queue, error: Exception) -> None:
        song = queue.songs.pop(0) if queue.songs else None
        self.distube.emit_error(error, queue, song)
        if queue.songs:
            await self.play_song(queue)
        else:
            self.distube.emit(Events.FINISH, queue)
            await queue.remove_voice()

    async def play_song(self, queue: Queue, emit_play_song: bool = True) -> None:
        if queue.stopped or not queue.songs:
            return
        song = queue.songs[0]
        try:
            await self.distube.handler.attach_stream_info(song)
            playable = song if song.stream["play_from_source"] else song.stream.get("song")
            url = playable.stream.get("url") if playable else song.stream.get("url")
            if not url:
                raise DisTubeError("NO_STREAM_URL", str(song))
            seek = queue._begin_time
            queue._begin_time = 0
            queue._generation += 1
            await queue.voice.play(
                url,
                executable=self.distube.options.ffmpeg.path,
                ffmpeg_args=queue.ffmpeg_args,
                filters=queue.filters.ffmpeg_args,
                seek=seek,
            )
            queue.playing = True
            queue.paused = False
            if emit_play_song:
                self.distube.emit(Events.PLAY_SONG, queue, song)
        except Exception as error:
            await self._handle_playing_error(queue, error)

    playSong = play_song
