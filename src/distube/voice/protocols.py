from __future__ import annotations

from typing import Any, Callable, Protocol, runtime_checkable


@runtime_checkable
class AudioSourceProtocol(Protocol):
    def read(self) -> bytes: ...

    def is_opus(self) -> bool: ...

    def cleanup(self) -> None: ...


@runtime_checkable
class VoiceClientProtocol(Protocol):
    channel: Any

    def play(self, source: Any, *, after: Callable[[Exception | None], None] | None = None) -> None: ...

    def stop(self) -> None: ...

    def pause(self) -> None: ...

    def resume(self) -> None: ...

    def is_playing(self) -> bool: ...

    def is_paused(self) -> bool: ...

    async def disconnect(self, *, force: bool = False) -> Any: ...


@runtime_checkable
class VoiceChannelProtocol(Protocol):
    id: Any
    guild: Any

    async def connect(self, **kwargs: Any) -> VoiceClientProtocol: ...
