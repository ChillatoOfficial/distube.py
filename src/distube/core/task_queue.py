from __future__ import annotations

import asyncio
from dataclasses import dataclass


@dataclass
class _Task:
    is_play: bool
    ready: asyncio.Future[None]


class TaskQueue:
    """FIFO async task gate compatible with the TypeScript TaskQueue API."""

    def __init__(self) -> None:
        self._tasks: list[_Task] = []

    async def queuing(self, is_play: bool = False) -> None:
        loop = asyncio.get_running_loop()
        ready: asyncio.Future[None] = loop.create_future()
        previous = self._tasks[-1].ready if self._tasks else None
        task = _Task(is_play, ready)
        self._tasks.append(task)
        if previous is not None:
            try:
                await previous
            except asyncio.CancelledError:
                if task in self._tasks:
                    index = self._tasks.index(task)
                    self._tasks.remove(task)
                    if index == 0 and not ready.done():
                        ready.set_result(None)
                raise

    def resolve(self) -> None:
        if not self._tasks:
            return
        task = self._tasks.pop(0)
        if not task.ready.done():
            task.ready.set_result(None)

    @property
    def remaining(self) -> int:
        return len(self._tasks)

    @property
    def has_play_task(self) -> bool:
        return any(task.is_play for task in self._tasks)

    hasPlayTask = property(lambda self: self.has_play_task)
