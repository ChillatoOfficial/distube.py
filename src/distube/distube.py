from __future__ import annotations

import asyncio
import inspect
from collections import defaultdict
from typing import Any, Callable

from .core.handler import DisTubeHandler
from .enums import RepeatMode
from .errors import DisTubeError
from .events import Events
from .managers.queue import QueueManager
from .managers.voice import VoiceManager
from .models import Playlist, Queue, Song
from .options import DEFAULT_FILTERS, Options
from .utils import is_url


class DisTube:
    def __init__(self, client: Any, options: dict[str, Any] | Options | None = None, **kwargs: Any) -> None:
        self.client = client
        if options is not None and not isinstance(options, (dict, Options)):
            raise DisTubeError("INVALID_TYPE", "object", options, "options")
        self.options = options if isinstance(options, Options) else Options(options, **kwargs)
        self.filters = {**DEFAULT_FILTERS, **(self.options.custom_filters or {})}
        self.plugins = list(self.options.plugins)
        self._listeners: dict[str, list[Callable[..., Any]]] = defaultdict(list)
        self._listener_tasks: set[asyncio.Task[Any]] = set()
        self.voices = VoiceManager(self)
        self.handler = DisTubeHandler(self)
        self.queues = QueueManager(self)
        for plugin in self.plugins:
            plugin.init(self)

    def on(self, event: Events | str, callback: Callable[..., Any]) -> DisTube:
        self._listeners[str(event.value if isinstance(event, Events) else event)].append(callback)
        return self

    def once(self, event: Events | str, callback: Callable[..., Any]) -> DisTube:
        name = str(event.value if isinstance(event, Events) else event)

        def wrapper(*args: Any) -> Any:
            self.off(name, wrapper)
            return callback(*args)

        return self.on(name, wrapper)

    def off(self, event: Events | str, callback: Callable[..., Any]) -> DisTube:
        name = str(event.value if isinstance(event, Events) else event)
        if callback in self._listeners[name]:
            self._listeners[name].remove(callback)
        return self

    def _listener_done(self, task: asyncio.Task[Any], name: str, args: tuple[Any, ...]) -> None:
        self._listener_tasks.discard(task)
        if task.cancelled():
            return
        error = task.exception()
        if error is not None and name != Events.ERROR.value:
            self.emit_error(error, args[0] if args and isinstance(args[0], Queue) else None)

    def emit(self, event: Events | str, *args: Any) -> None:
        name = str(event.value if isinstance(event, Events) else event)
        for callback in tuple(self._listeners[name]):
            try:
                result = callback(*args)
                if inspect.isawaitable(result):
                    task = asyncio.create_task(result)
                    self._listener_tasks.add(task)
                    task.add_done_callback(lambda done, n=name, a=args: self._listener_done(done, n, a))
            except Exception as error:
                if name != Events.ERROR.value:
                    self.emit_error(error, args[0] if args and isinstance(args[0], Queue) else None)

    def emit_error(self, error: Exception, queue: Queue | None, song: Song | None = None) -> None:
        self.emit(Events.ERROR, error, queue, song)

    emitError = emit_error
    debug = lambda self, message: self.emit(Events.DEBUG, message)

    async def play(self, voice_channel: Any, song: str | Song | Playlist, options: dict[str, Any] | None = None, **kwargs: Any) -> Queue:
        if options is not None and not isinstance(options, dict):
            raise DisTubeError("INVALID_TYPE", "object", options, "options")
        opts = {**(options or {}), **kwargs}
        if not hasattr(voice_channel, "connect") or not hasattr(voice_channel, "guild"):
            raise DisTubeError("INVALID_TYPE", "VoiceChannel", voice_channel, "voice_channel")
        queue = self.get_queue(voice_channel)
        created = queue is None
        if created:
            queue = await self.queues.create(voice_channel, opts.get("text_channel") or opts.get("textChannel"))
        elif (
            self.options.join_new_voice_channel
            and getattr(queue.voice.channel, "id", None) != getattr(voice_channel, "id", None)
        ):
            await queue.voice.join(voice_channel)
        await queue._task_queue.queuing(True)
        try:
            resolved = await self.handler.resolve(song, member=opts.get("member"), metadata=opts.get("metadata"))
            resolved_songs = resolved.songs if isinstance(resolved, Playlist) else [resolved]
            if not self.options.nsfw and any(value.age_restricted for value in resolved_songs):
                raise DisTubeError("NSFW_DISABLED")
            first = not queue.songs
            skip = opts.get("skip", False)
            if not isinstance(skip, bool):
                raise DisTubeError("INVALID_TYPE", "boolean", skip, "skip")
            raw_position = opts.get("position", 1 if skip else 0)
            if isinstance(raw_position, bool) or not isinstance(raw_position, int):
                raise DisTubeError("INVALID_TYPE", "integer", raw_position, "position")
            position = raw_position
            if isinstance(resolved, Playlist):
                queue.add_to_queue(resolved.songs, position)
                if not first or self.options.emit_add_list_when_creating_queue:
                    self.emit(Events.ADD_LIST, queue, resolved)
            else:
                queue.add_to_queue(resolved, position)
                if not first or self.options.emit_add_song_when_creating_queue:
                    self.emit(Events.ADD_SONG, queue, resolved)
            if first:
                await queue.play()
            elif skip:
                # Match DisTube's skip semantics: the old current song becomes
                # history before the inserted song starts.
                await queue._jump_unlocked(1)
            return queue
        except Exception:
            if created and not queue.stopped:
                await queue.remove_voice()
            raise
        finally:
            queue._task_queue.resolve()

    async def create_custom_playlist(self, songs: list[str | Song], options: dict[str, Any] | None = None, **kwargs: Any) -> Playlist:
        if not isinstance(songs, list):
            raise DisTubeError("INVALID_TYPE", "Array", songs, "songs")
        if options is not None and not isinstance(options, dict):
            raise DisTubeError("INVALID_TYPE", "object", options, "options")
        opts = {**(options or {}), **kwargs}
        valid = [song for song in songs if isinstance(song, Song) or (isinstance(song, str) and is_url(song))]
        if not valid:
            raise DisTubeError("NO_VALID_SONG")

        async def resolve(value: str | Song) -> Song | None:
            try:
                result = await self.handler.resolve(value, member=opts.get("member"), metadata=opts.get("metadata"))
                return result if isinstance(result, Song) else None
            except Exception:
                return None

        if opts.get("parallel", True):
            resolved = [value for value in await asyncio.gather(*(resolve(value) for value in valid)) if value]
        else:
            resolved = []
            for value in valid:
                result = await resolve(value)
                if result:
                    resolved.append(result)
        return Playlist(
            {
                "source": opts.get("source", "custom"),
                "name": opts.get("name"),
                "url": opts.get("url"),
                "thumbnail": opts.get("thumbnail") or next((s.thumbnail for s in resolved if s.thumbnail), None),
                "songs": resolved,
            },
            member=opts.get("member"),
            metadata=opts.get("metadata"),
        )

    createCustomPlaylist = create_custom_playlist

    def get_queue(self, guild: Any) -> Queue | None:
        try:
            return self.queues.get(guild)
        except ValueError:
            return None

    getQueue = get_queue

    def _queue(self, guild: Any) -> Queue:
        queue = self.get_queue(guild)
        if queue is None:
            raise DisTubeError("NO_QUEUE")
        return queue

    async def pause(self, guild: Any) -> Queue: return await self._queue(guild).pause()
    async def resume(self, guild: Any) -> Queue: return await self._queue(guild).resume()
    async def stop(self, guild: Any) -> None: await self._queue(guild).stop()
    def set_volume(self, guild: Any, percent: float) -> Queue: return self._queue(guild).set_volume(percent)
    setVolume = set_volume
    async def skip(self, guild: Any, options: dict[str, Any] | None = None) -> Song: return await self._queue(guild).skip(options)
    async def previous(self, guild: Any) -> Song: return await self._queue(guild).previous()
    async def shuffle(self, guild: Any) -> Queue: return await self._queue(guild).shuffle()
    async def jump(self, guild: Any, position: int, options: dict[str, Any] | None = None) -> Song: return await self._queue(guild).jump(position, options)
    def set_repeat_mode(self, guild: Any, mode: RepeatMode | int | None = None) -> RepeatMode: return self._queue(guild).set_repeat_mode(mode)
    setRepeatMode = set_repeat_mode
    def toggle_autoplay(self, guild: Any) -> bool: return self._queue(guild).toggle_autoplay()
    toggleAutoplay = toggle_autoplay
    async def seek(self, guild: Any, time: float) -> Queue: return await self._queue(guild).seek(time)
