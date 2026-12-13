import asyncio
from typing import List, Tuple

import pytest

from infrastructure.queue.async_processing_queue import AsyncProcessingQueue


async def _drain(queue: AsyncProcessingQueue, timeout: float = 5.0) -> None:
    await asyncio.wait_for(queue.queue.join(), timeout)


def test_processes_all_enqueued_pages():
    processed: List[Tuple[str, int]] = []

    async def processor(job_id: str, page_number: int, _file_path: str) -> None:
        processed.append((job_id, page_number))

    async def scenario() -> None:
        queue = AsyncProcessingQueue(page_processor=processor, max_concurrent=2)
        await queue.start()
        for page_number in (1, 2, 3):
            await queue.enqueue_page("job", page_number, "/kitap.pdf")
        await _drain(queue)
        await queue.stop()

    asyncio.run(scenario())
    assert sorted(processed) == [("job", 1), ("job", 2), ("job", 3)]


def test_default_concurrency_runs_two_pages_at_once():
    """Aşama 1 (E5) öncesi referans: tek GPU'da aynı anda 2 sayfa işleniyor."""
    running = 0
    peak = 0

    async def processor(_job_id: str, _page_number: int, _file_path: str) -> None:
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.05)
        running -= 1

    async def scenario() -> None:
        queue = AsyncProcessingQueue(page_processor=processor)
        await queue.start()
        for page_number in range(1, 7):
            await queue.enqueue_page("job", page_number, "/kitap.pdf")
        await _drain(queue)
        await queue.stop()

    asyncio.run(scenario())
    assert peak == 2


def test_cancel_skips_pending_pages_of_that_job_only():
    processed: List[Tuple[str, int]] = []

    async def scenario() -> None:
        done = asyncio.Event()

        async def processor(job_id: str, page_number: int, _file_path: str) -> None:
            processed.append((job_id, page_number))
            done.set()

        queue = AsyncProcessingQueue(page_processor=processor, max_concurrent=1)
        await queue.enqueue_page("iptal", 1, "/a.pdf")
        await queue.enqueue_page("iptal", 2, "/a.pdf")
        await queue.enqueue_page("devam", 1, "/b.pdf")
        await queue.cancel_job("iptal")
        await queue.start()
        await asyncio.wait_for(done.wait(), 5)
        await asyncio.sleep(0.05)  # iptal edilen sayfalar yine de işlenirse yakalansın
        await queue.stop()

    asyncio.run(scenario())
    assert processed == [("devam", 1)]


@pytest.mark.xfail(
    strict=True,
    reason="cancel_job, başka işlere ait sayfaları kuyruğa geri koyarken task_done çağırmıyor; "
    "bitmemiş iş sayacı şişiyor ve queue.join() hiç dönmüyor. Aşama 1'de düzeltilecek.",
)
def test_cancel_keeps_unfinished_task_counter_consistent():
    async def processor(*_args) -> None:
        return None

    async def scenario() -> Tuple[int, int]:
        queue = AsyncProcessingQueue(page_processor=processor, max_concurrent=1)
        await queue.enqueue_page("iptal", 1, "/a.pdf")
        await queue.enqueue_page("devam", 1, "/b.pdf")
        await queue.cancel_job("iptal")
        return queue.queue.qsize(), queue.queue._unfinished_tasks

    size, unfinished = asyncio.run(scenario())
    assert unfinished == size


def test_cancel_interrupts_running_page():
    started = []
    finished = []

    async def scenario() -> None:
        running = asyncio.Event()

        async def processor(job_id: str, page_number: int, _file_path: str) -> None:
            started.append(page_number)
            running.set()
            await asyncio.sleep(10)
            finished.append(page_number)

        queue = AsyncProcessingQueue(page_processor=processor, max_concurrent=1)
        await queue.start()
        await queue.enqueue_page("job", 1, "/a.pdf")
        await asyncio.wait_for(running.wait(), 5)
        await queue.cancel_job("job")
        await _drain(queue)
        await queue.stop()

    asyncio.run(scenario())
    assert started == [1]
    assert finished == []
