"""OCR starts in the background; pages wait for it in the queue (main.start_processing).

The queue is sized from the OCR engine's capabilities (Aşama 2.4).
"""

import asyncio

from domain.value_objects.ocr_capabilities import OcrCapabilities
from infrastructure.queue.async_processing_queue import AsyncProcessingQueue
from main import start_processing
from tests.fakes import FakeOCREngine


class _Engine:
    """Loads its models when told to; ``result`` is what start() does then."""

    def __init__(self, result=True, max_batch=1):
        self.loaded = asyncio.Event()
        self._result = result
        self._max_batch = max_batch

    async def start(self) -> bool:
        await self.loaded.wait()
        if isinstance(self._result, Exception):
            raise self._result
        return self._result

    async def capabilities(self) -> OcrCapabilities:
        return OcrCapabilities(
            engine="fake", engine_version=None, max_batch=self._max_batch, device=None, languages=None
        )


def _run(engine_args: dict, before_load=None):
    """Upload pages 1 and 2 while the models load; return (queue, pages before, pages after)."""

    async def scenario():
        done = []

        async def process(job_id, page_number, file_path):
            done.append((job_id, page_number))

        engine, queue = _Engine(**engine_args), AsyncProcessingQueue(process)
        start = asyncio.create_task(start_processing(engine, queue))
        await queue.enqueue_page("a", 1, "a.pdf")
        await queue.enqueue_page("b", 1, "b.pdf")
        await asyncio.sleep(0.05)
        before = list(done)
        if before_load:
            await before_load(queue)
        engine.loaded.set()
        await start
        await asyncio.wait_for(queue.queue.join(), timeout=5)
        await queue.stop()
        return queue, before, sorted(done)

    return asyncio.run(scenario())


def test_pages_wait_until_the_models_are_loaded():
    _, before, after = _run({})
    assert before == []
    assert after == [("a", 1), ("b", 1)]


def test_a_document_can_be_cancelled_while_the_models_load():
    _, _, after = _run({}, before_load=lambda queue: queue.cancel_job("a"))
    assert after == [("b", 1)]


def test_queue_width_follows_the_engine_batch_limit():
    assert _run({})[0].max_concurrent == 2
    assert _run({"max_batch": 3})[0].max_concurrent == 6


def test_the_queue_still_starts_when_ocr_does_not():
    # Pages then fail (or restart the worker) instead of waiting forever.
    for result in (False, RuntimeError("no GPU")):
        assert _run({"result": result})[2] == [("a", 1), ("b", 1)]


def test_fake_engine_reports_capabilities():
    capabilities = asyncio.run(FakeOCREngine().capabilities())
    assert capabilities.pages_in_flight == 2
