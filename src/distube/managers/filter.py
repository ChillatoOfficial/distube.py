from __future__ import annotations

import asyncio
from typing import Any

from ..errors import DisTubeError
from .base import BaseManager


class FilterManager(BaseManager[dict[str, str]]):
    def __init__(self, queue: Any) -> None:
        super().__init__(queue.distube)
        self.queue = queue

    def _resolve(self, value: str | dict[str, str]) -> dict[str, str]:
        if isinstance(value, str) and value in self.distube.filters:
            return {"name": value, "value": self.distube.filters[value]}
        if isinstance(value, dict) and isinstance(value.get("name"), str) and isinstance(value.get("value"), str):
            return value
        raise DisTubeError("INVALID_TYPE", "FilterResolvable", value, "filter")

    async def _restart(self) -> None:
        await self.queue._task_queue.queuing()
        try:
            if self.queue.songs and not self.queue.stopped:
                self.queue._begin_time = self.queue.current_time
                await self.queue._restart_current(False)
        finally:
            self.queue._task_queue.resolve()

    def _apply(self) -> None:
        if not self.queue.songs or self.queue.stopped:
            return
        task = asyncio.create_task(self._restart())
        task.add_done_callback(self._handle_restart_error)

    def _handle_restart_error(self, task: asyncio.Task[None]) -> None:
        if task.cancelled():
            return
        error = task.exception()
        if error is not None:
            song = self.queue.songs[0] if self.queue.songs else None
            self.distube.emit_error(error, self.queue, song)

    def add(self, filters: Any, override: bool = False) -> FilterManager:
        values = filters if isinstance(filters, list) else [filters]
        resolved = [self._resolve(value) for value in values]
        for value in resolved:
            if override or value["name"] not in self.collection:
                self.collection[value["name"]] = value
        self._apply()
        return self

    def set(self, filters: list[Any]) -> FilterManager:
        if not isinstance(filters, list):
            raise DisTubeError("INVALID_TYPE", "Array<FilterResolvable>", filters, "filters")
        resolved = [self._resolve(value) for value in filters]
        self.collection = {value["name"]: value for value in resolved}
        self._apply()
        return self

    def clear(self) -> FilterManager:
        return self.set([])

    def remove(self, filters: Any) -> FilterManager:
        values = filters if isinstance(filters, list) else [filters]
        for value in values:
            self.collection.pop(self._resolve(value)["name"], None)
        self._apply()
        return self

    def has(self, filter_: Any) -> bool:
        name = filter_ if isinstance(filter_, str) else self._resolve(filter_)["name"]
        return name in self.collection

    @property
    def names(self) -> list[str]:
        return list(self.collection)

    @property
    def values(self) -> list[dict[str, str]]:
        return list(self.collection.values())

    @property
    def ffmpeg_args(self) -> dict[str, str]:
        return {"af": ",".join(value["value"] for value in self.values)} if self.collection else {}

    ffmpegArgs = property(lambda self: self.ffmpeg_args)

    def __str__(self) -> str:
        return ",".join(self.names)
