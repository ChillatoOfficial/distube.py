from __future__ import annotations

import asyncio
import importlib
import inspect
import math
import subprocess
import time
from typing import Any, Callable
from urllib.parse import urlparse

from ..compat import apply_dave_compat_patch
from ..errors import DisTubeError

_DISCORD_MODULES = ("discord", "nextcord", "disnake")


def _discord_module() -> Any:
    for module_name in _DISCORD_MODULES:
        try:
            return importlib.import_module(module_name)
        except ImportError:
            continue
    raise DisTubeError("DISCORD_AUDIO_UNAVAILABLE")


def _audio_classes() -> tuple[type[Any], type[Any] | None]:
    for module_name in _DISCORD_MODULES:
        try:
            module = importlib.import_module(module_name)
        except ImportError:
            continue
        ffmpeg = getattr(module, "FFmpegPCMAudio", None)
        transformer = getattr(module, "PCMVolumeTransformer", None)
        if ffmpeg is not None:
            return ffmpeg, transformer
    raise DisTubeError("DISCORD_AUDIO_UNAVAILABLE")


def _ffmpeg_options(
    args: dict[str, dict[str, Any]],
    filters: dict[str, Any],
    *,
    url: str,
) -> tuple[str | None, str | None]:
    global_args = dict(args.get("global", {}))
    input_args = dict(args.get("input", {}))
    if urlparse(url).scheme in {"http", "https"}:
        input_args = {
            "reconnect": 1,
            "reconnect_streamed": 1,
            "reconnect_delay_max": 5,
            **input_args,
        }
    # FFmpegPCMAudio already forces signed 16-bit, 48 kHz, stereo PCM.
    # Only disable video here to avoid duplicate -ac/-ar arguments.
    output_args = {
        "vn": True,
        **args.get("output", {}),
        **filters,
    }

    def render(values: dict[str, Any]) -> str | None:
        parts: list[str] = []
        for key, value in values.items():
            flag = key if str(key).startswith("-") else f"-{key}"
            if value is False or value is None:
                continue
            parts.append(flag)
            if value is not True:
                if isinstance(value, list):
                    parts.extend(str(item) for item in value if item is not None)
                else:
                    parts.append(str(value))
        return " ".join(parts) or None

    before_parts = [value for value in (render(global_args), render(input_args)) if value]
    return " ".join(before_parts) or None, render(output_args)


class DiscordVoiceAdapter:
    """Duck-typed adapter for discord.py, py-cord, nextcord and disnake."""

    def __init__(self, channel: Any, *, loop: asyncio.AbstractEventLoop | None = None) -> None:
        self.channel = channel
        self.id = str(getattr(getattr(channel, "guild", None), "id", getattr(channel, "guild_id", "")))
        self.client: Any = getattr(getattr(channel, "guild", None), "voice_client", None)
        self.loop = loop
        self._volume = 50.0
        self._started_at = 0.0
        self._seek = 0.0
        self._paused_at: float | None = None
        self._paused_total = 0.0
        self._generation = 0
        self._listeners: dict[str, list[Callable[..., Any]]] = {}
        self._stderr_process: Any = None
        self._source: Any = None
        self._stderr_path: str | None = None

    def on(self, event: str, callback: Callable[..., Any]) -> DiscordVoiceAdapter:
        self._listeners.setdefault(event, []).append(callback)
        return self

    def off(self, event: str, callback: Callable[..., Any]) -> DiscordVoiceAdapter:
        callbacks = self._listeners.get(event, [])
        if callback in callbacks:
            callbacks.remove(callback)
        return self

    def _emit(self, event: str, *args: Any) -> None:
        for callback in tuple(self._listeners.get(event, [])):
            try:
                result = callback(*args)
                if inspect.isawaitable(result):
                    task = asyncio.create_task(result)
                    task.add_done_callback(self._consume_listener_error)
            except Exception as error:
                if event != "error":
                    self._emit("error", error)

    def _consume_listener_error(self, task: asyncio.Task[Any]) -> None:
        if task.cancelled():
            return
        error = task.exception()
        if error is not None:
            self._emit("error", error)

    async def join(self, channel: Any = None) -> DiscordVoiceAdapter:
        apply_dave_compat_patch()
        if channel is not None:
            self.channel = channel
        guild = getattr(self.channel, "guild", None)
        existing = getattr(guild, "voice_client", None)
        if existing is not None:
            current = getattr(existing, "channel", None)
            if (
                getattr(current, "id", None) != getattr(self.channel, "id", None)
                and hasattr(existing, "move_to")
            ):
                await existing.move_to(self.channel)
            self.client = existing
        else:
            self.client = await self.channel.connect()
        self.loop = self.loop or asyncio.get_running_loop()
        return self

    async def leave(self, error: Exception | None = None) -> None:
        self._generation += 1
        client, self.client = self.client, None
        if client is not None:
            disconnect = getattr(client, "disconnect", None)
            if disconnect:
                try:
                    result = disconnect(force=True)
                except TypeError:
                    result = disconnect()
                if inspect.isawaitable(result):
                    await result
        self._emit("disconnect", error)

    def _after(self, generation: int, error: Exception | None) -> None:
        loop = self.loop
        if loop is None or loop.is_closed():
            return

        def dispatch() -> None:
            if generation != self._generation:
                return
            self._emit("error" if error else "finish", error) if error else self._emit("finish")

        loop.call_soon_threadsafe(dispatch)

    async def play(
        self,
        url: str,
        *,
        executable: str = "ffmpeg",
        ffmpeg_args: dict[str, dict[str, Any]] | None = None,
        filters: dict[str, Any] | None = None,
        seek: float = 0,
    ) -> None:
        if self.client is None:
            await self.join()
        ffmpeg, transformer = _audio_classes()
        module = _discord_module()
        opus = getattr(module, "opus", None)
        is_loaded = getattr(opus, "is_loaded", None)
        if callable(is_loaded) and not is_loaded():
            loader = getattr(opus, "_load_default", None)
            if callable(loader):
                loader()
            if not is_loaded():
                raise DisTubeError("OPUS_NOT_LOADED")
        before, options = _ffmpeg_options(ffmpeg_args or {}, filters or {}, url=url)
        if seek > 0:
            before = f"-ss {seek} {before or ''}".strip()
        # Truncate on each playback so diagnostics always describe the latest run.
        stderr_file = open("distube-ffmpeg.log", "wb", buffering=0)
        kwargs = {
            "executable": executable,
            "stderr": stderr_file,
        }
        if before:
            kwargs["before_options"] = before
        if options:
            kwargs["options"] = options
        self.stop()
        source = ffmpeg(url, **kwargs)
        self._stderr_process = getattr(source, "_process", None)
        process = self._stderr_process
        if process is not None:
            await asyncio.sleep(0.25)
            return_code = process.poll()
            if return_code is not None:
                stderr_file.close()
                try:
                    detail = await asyncio.to_thread(
                        lambda: open("distube-ffmpeg.log", "r", encoding="utf-8", errors="replace").read()
                    )
                except OSError:
                    detail = ""
                raise DisTubeError(
                    "FFMPEG_EXITED",
                    return_code,
                    detail.strip() or "FFmpeg exited before producing audio",
                )
        # Keep the raw PCM source for playback. Volume transformers add another
        # wrapper layer and are not needed to validate basic Discord playback.
        # Pass the native FFmpegPCMAudio directly to the Discord voice player.
        # Wrapping or pre-reading the source can interfere with the player's
        # timing/thread assumptions even when the probed frame is valid.
        self._source = source
        generation = self._generation
        self._seek = seek
        self._started_at = time.monotonic()
        self._paused_at = None
        self._paused_total = 0.0
        self.client.play(self._source, after=lambda error: self._after(generation, error))
        is_connected = getattr(self.client, "is_connected", lambda: None)()
        is_playing = getattr(self.client, "is_playing", lambda: None)()
        encoder = getattr(self.client, "encoder", None) or getattr(self.client, "_encoder", None)
        endpoint = getattr(getattr(self.client, "ws", None), "endpoint", None)
        mode = getattr(self.client, "mode", None)
        self._emit(
            "debug",
            f"Voice playback started: connected={is_connected!r}, playing={is_playing!r}, "
            f"opus_loaded={is_loaded() if callable(is_loaded) else None!r}, "
            f"encoder={type(encoder).__name__ if encoder is not None else None!r}, "
            f"mode={mode!r}, endpoint={endpoint!r}, "
            f"before={before!r}, options={options!r}, source={type(self._source).__name__}",
        )
        # FFmpeg diagnostics are written to distube-ffmpeg.log. Passing PIPE
        # without continuously draining it can block FFmpeg and produce silence.

    def stop(self) -> None:
        self._generation += 1
        if self.client is not None:
            self.client.stop()

    def pause(self) -> None:
        if self.client is not None:
            self.client.pause()
            self._paused_at = time.monotonic()

    def unpause(self) -> None:
        if self.client is not None:
            self.client.resume()
            if self._paused_at is not None:
                self._paused_total += time.monotonic() - self._paused_at
                self._paused_at = None

    resume = unpause

    @property
    def playback_time(self) -> float:
        if not self._started_at:
            return self._seek
        end = self._paused_at or time.monotonic()
        return max(self._seek, self._seek + end - self._started_at - self._paused_total)

    playbackTime = property(lambda self: self.playback_time)

    @property
    def volume(self) -> float:
        return self._volume

    @volume.setter
    def volume(self, value: float) -> None:
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
            or value < 0
        ):
            raise DisTubeError("INVALID_TYPE", "finite non-negative number", value, "volume")
        self._volume = float(value)
        source = getattr(self.client, "source", None)
        if source is not None and hasattr(source, "volume"):
            source.volume = self._volume / 100
