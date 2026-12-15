"""Share one GPU between many coroutines by running their work in batches.

Every caller adds its item to a pending list and waits for its own result.
Whoever holds the GPU lock takes up to ``max_batch`` pending items, in
arrival order, and runs them in one call on a worker thread. Items that
arrive while a batch is running form the next batch, so callers that keep
more items in flight than ``max_batch`` keep the GPU full.

There is no background task: the batch is run by one of the waiting
callers, and the lock and pending list are rebuilt when the batcher is
first used from a new event loop (tests call ``asyncio.run`` once per page).
"""

import asyncio
from typing import Any, Callable, List, Sequence, Tuple


class GpuBatcher:
    def __init__(self, run_batch: Callable[[List[Any]], Sequence[Any]], max_batch: int):
        """
        Args:
            run_batch: Blocking function that processes a list of items and
                returns one result per item, in the same order. It runs on a
                worker thread, never two at a time.
            max_batch: Largest number of items handed to ``run_batch`` at once.
        """
        if max_batch < 1:
            raise ValueError("max_batch must be at least 1")
        self._run_batch = run_batch
        self.max_batch = max_batch
        self._loop = None
        self._pending: List[Tuple[Any, asyncio.Future]] = []
        self._lock = asyncio.Lock()

    async def submit(self, item: Any) -> Any:
        """Process ``item`` in some batch and return its result.

        If ``run_batch`` raises, every item of that batch gets the exception.
        Cancelling the caller drops its item if it has not started yet; a
        batch that has started always runs to the end and then frees the GPU.
        """
        loop = asyncio.get_running_loop()
        if loop is not self._loop:
            # asyncio primitives belong to one loop; anything left from an old
            # loop can never complete.
            self._loop = loop
            self._lock = asyncio.Lock()
            self._pending = []
        future = loop.create_future()
        self._pending.append((item, future))
        try:
            while not future.done():
                await self._lock.acquire()
                if future.done():
                    self._lock.release()
                    break
                batch = self._take_batch()
                # The task owns the lock from here and releases it when the batch
                # ends, even if this caller is cancelled while waiting on it.
                await asyncio.shield(asyncio.ensure_future(self._run(batch)))
            return await future
        finally:
            if not future.done():
                future.cancel()

    def _take_batch(self) -> List[Tuple[Any, asyncio.Future]]:
        self._pending = [entry for entry in self._pending if not entry[1].done()]
        batch = self._pending[: self.max_batch]
        self._pending = self._pending[self.max_batch :]
        return batch

    async def _run(self, batch: List[Tuple[Any, asyncio.Future]]) -> None:
        try:
            items = [item for item, _ in batch]
            try:
                results = await asyncio.to_thread(self._run_batch, items)
                if len(results) != len(items):
                    raise RuntimeError(
                        f"run_batch returned {len(results)} results for {len(items)} items"
                    )
            except Exception as error:
                for _, future in batch:
                    if not future.done():
                        future.set_exception(error)
            else:
                for (_, future), result in zip(batch, results):
                    if not future.done():
                        future.set_result(result)
        finally:
            self._lock.release()
