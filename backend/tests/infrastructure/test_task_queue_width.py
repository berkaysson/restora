"""The queue is sized from the OCR engine's capabilities at startup (Aşama 2.4)."""

import asyncio

import pytest

import api.dependencies as dependencies
from tests.fakes import FakeOCREngine


@pytest.fixture
def fresh_queue(monkeypatch):
    monkeypatch.setattr(dependencies, "_task_queue_instance", None)
    monkeypatch.setattr(dependencies, "_task_queue_width", 2)


def test_queue_width_defaults_to_two(fresh_queue):
    assert dependencies.get_task_queue().max_concurrent == 2


def test_queue_width_follows_the_engine_batch_limit(fresh_queue):
    dependencies.set_task_queue_width(6)  # e.g. capabilities with max_batch 3
    assert dependencies.get_task_queue().max_concurrent == 6


def test_queue_width_cannot_change_once_the_queue_exists(fresh_queue):
    dependencies.get_task_queue()
    with pytest.raises(RuntimeError):
        dependencies.set_task_queue_width(4)


def test_fake_engine_reports_capabilities():
    capabilities = asyncio.run(FakeOCREngine().capabilities())
    assert capabilities.pages_in_flight == 2
