"""capabilities reports the device the model is on, not what torch could use."""

import sys
from types import SimpleNamespace

import pytest

from restora_surya import models
from restora_surya.server import _device


@pytest.fixture
def torch_with_gpu(monkeypatch):
    cuda = SimpleNamespace(is_available=lambda: True, get_device_name=lambda device: "Test GPU")
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace(cuda=cuda))


def _put_model_on(monkeypatch, device_type):
    model = SimpleNamespace(device=SimpleNamespace(type=device_type))
    monkeypatch.setattr(models, "foundation_predictor", SimpleNamespace(model=model))


def test_model_on_the_gpu(monkeypatch, torch_with_gpu):
    _put_model_on(monkeypatch, "cuda")
    assert _device() == "cuda: Test GPU"


def test_model_forced_to_the_cpu_although_there_is_a_gpu(monkeypatch, torch_with_gpu):
    _put_model_on(monkeypatch, "cpu")
    assert _device() == "cpu"
