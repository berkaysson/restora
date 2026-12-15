import asyncio
import threading
import time

import pytest

from restora_surya.batcher import GpuBatcher


class Recorder:
    """A fake GPU: records each batch and how many ran at the same time."""

    def __init__(self, delay: float = 0.05, fail_on=None):
        self.batches = []
        self.delay = delay
        self.fail_on = fail_on
        self.running = 0
        self.max_running = 0
        self._guard = threading.Lock()

    def __call__(self, items):
        with self._guard:
            self.running += 1
            self.max_running = max(self.max_running, self.running)
        try:
            time.sleep(self.delay)
            self.batches.append(list(items))
            if self.fail_on is not None and self.fail_on in items:
                raise RuntimeError("gpu fell over")
            return [item * 10 for item in items]
        finally:
            with self._guard:
                self.running -= 1


def test_single_item_is_run_alone():
    gpu = Recorder()
    batcher = GpuBatcher(gpu, max_batch=4)

    assert asyncio.run(batcher.submit(1)) == 10
    assert gpu.batches == [[1]]


def test_items_waiting_for_the_gpu_are_batched_together():
    gpu = Recorder()
    batcher = GpuBatcher(gpu, max_batch=4)

    async def main():
        return await asyncio.gather(*(batcher.submit(i) for i in range(5)))

    assert asyncio.run(main()) == [0, 10, 20, 30, 40]
    # The first caller finds only itself; the rest queue up while it runs.
    assert gpu.batches == [[0], [1, 2, 3, 4]]


def test_batches_never_exceed_max_batch_and_keep_arrival_order():
    gpu = Recorder()
    batcher = GpuBatcher(gpu, max_batch=3)

    async def main():
        return await asyncio.gather(*(batcher.submit(i) for i in range(8)))

    assert asyncio.run(main()) == [i * 10 for i in range(8)]
    assert all(len(batch) <= 3 for batch in gpu.batches)
    assert [item for batch in gpu.batches for item in batch] == list(range(8))


def test_only_one_batch_runs_at_a_time():
    gpu = Recorder(delay=0.02)
    batcher = GpuBatcher(gpu, max_batch=2)

    async def main():
        await asyncio.gather(*(batcher.submit(i) for i in range(9)))

    asyncio.run(main())
    assert gpu.max_running == 1


def test_a_failing_batch_fails_only_its_own_items():
    gpu = Recorder(fail_on=2)
    batcher = GpuBatcher(gpu, max_batch=4)

    async def main():
        return await asyncio.gather(*(batcher.submit(i) for i in range(5)), return_exceptions=True)

    results = asyncio.run(main())
    # Batches: [0], [1, 2, 3, 4]; item 2 breaks the second one.
    assert results[0] == 0
    assert all(isinstance(r, RuntimeError) for r in results[1:])


def test_wrong_number_of_results_is_an_error():
    batcher = GpuBatcher(lambda items: [], max_batch=4)

    with pytest.raises(RuntimeError, match="0 results for 1 items"):
        asyncio.run(batcher.submit(1))


def test_cancelled_waiting_item_is_dropped_from_later_batches():
    gpu = Recorder(delay=0.1)
    batcher = GpuBatcher(gpu, max_batch=4)

    async def main():
        first = asyncio.ensure_future(batcher.submit(0))
        await asyncio.sleep(0.02)  # 0 is on the GPU now
        doomed = asyncio.ensure_future(batcher.submit(1))
        kept = asyncio.ensure_future(batcher.submit(2))
        await asyncio.sleep(0)
        doomed.cancel()
        return await first, await kept, doomed.cancelled()

    assert asyncio.run(main()) == (0, 20, True)
    assert gpu.batches == [[0], [2]]


def test_cancelling_the_caller_that_runs_a_batch_still_finishes_it():
    gpu = Recorder(delay=0.1)
    batcher = GpuBatcher(gpu, max_batch=4)

    async def main():
        leader = asyncio.ensure_future(batcher.submit(0))
        await asyncio.sleep(0)
        follower = asyncio.ensure_future(batcher.submit(1))
        await asyncio.sleep(0.02)  # batch [0] is running, 1 waits
        leader.cancel()
        # The GPU is freed after batch [0] ends, so 1 still gets processed.
        return await follower, leader.cancelled()

    assert asyncio.run(main()) == (10, True)
    assert gpu.batches == [[0], [1]]
    assert gpu.max_running == 1


def test_max_batch_must_be_positive():
    with pytest.raises(ValueError):
        GpuBatcher(lambda items: items, max_batch=0)


def test_works_across_event_loops():
    gpu = Recorder(delay=0.01)
    batcher = GpuBatcher(gpu, max_batch=4)

    async def main():
        return await asyncio.gather(*(batcher.submit(i) for i in range(3)))

    # Contention binds an asyncio.Lock to its loop; a second asyncio.run must still work.
    assert asyncio.run(main()) == [0, 10, 20]
    assert asyncio.run(main()) == [0, 10, 20]
