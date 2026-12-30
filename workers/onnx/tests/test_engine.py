"""Image and decoding steps around the models, without the models."""

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
pytest.importorskip("onnxruntime")
pytest.importorskip("yaml")

from restora_onnx import engine as engine_module  # noqa: E402
from restora_onnx.engine import Engine, clockwise, cut_out  # noqa: E402


class Session:
    def __init__(self, answer):
        self.answer = answer
        self.shapes = []

    def run(self, _, inputs):
        self.shapes.append(inputs["x"].shape)
        return [self.answer(inputs["x"])]


@pytest.fixture
def engine():
    made = Engine.__new__(Engine)
    made._letters = ["", "a", "ı", "ū", " "]
    made._unwanted = np.array([False, False, False, True, False])
    made._pixel_threshold, made._box_threshold, made._unclip = 0.2, 0.45, 1.4
    return made


def scores(*steps):
    """One row of class scores per step; the first number is the best class."""
    out = np.zeros((len(steps), 5), np.float32)
    for row, classes in enumerate(steps):
        for rank, index in enumerate(classes):
            out[row, index] = 0.8 - 0.3 * rank
    return out


def test_repeated_steps_are_one_letter_and_gaps_separate_double_letters(engine):
    text, confidence = engine._decode(scores([1], [1], [0], [1], [4], [2]))

    assert text == "aa ı"
    assert confidence == pytest.approx(0.8)


def test_a_letter_of_another_language_gives_way_to_the_next_best(engine):
    assert engine._decode(scores([3, 2]))[0] == "ı"


def test_nothing_read(engine):
    assert engine._decode(scores([0], [0])) == ("", 0.0)


def test_turkish_letters_are_wanted():
    assert set("ığüşöçİĞÜŞÖÇâîû") <= engine_module.LETTERS


def test_lines_are_batched_by_width_and_keep_their_order(engine):
    # Each line is answered with "a" or "ı", by the colour of its image.
    def answer(x):
        rows = [scores([2] if row[0, 0, 0] > 0 else [1]) for row in x]
        return np.stack(rows)

    engine._recognition = Session(answer)
    dark, light = np.zeros((48, 100, 3), np.uint8), np.full((48, 700, 3), 255, np.uint8)

    results = engine.read_lines([dark, light, dark] * 4)

    assert [text for text, _ in results] == ["a", "ı", "a"] * 4
    assert sorted(engine._recognition.shapes) == [(8, 3, 48, 320), (8, 3, 48, 800)]


def test_find_lines_returns_page_coordinates_of_a_large_page(engine):
    def answer(x):  # one line, 400 x 20 at (100, 200) of the shrunk page
        found = np.zeros((1, 1, *x.shape[2:]), np.float32)
        found[0, 0, 200:220, 100:500] = 0.9
        return found

    engine._detection = Session(answer)
    boxes = engine.find_lines(np.zeros((4096, 3000, 3), np.uint8))

    assert engine._detection.shapes == [(1, 3, 2048, 1536)]
    (box,) = boxes
    assert box[0] == pytest.approx([200 - 27, 400 - 27], abs=4)  # twice as far, and grown
    assert box[2] == pytest.approx([1000 + 27, 440 + 27], abs=4)


def test_corners_go_clockwise_from_the_top_left():
    corners = np.array([[90, 12], [10, 30], [10, 10], [90, 32]], np.float32)

    assert clockwise(corners).tolist() == [[10, 10], [90, 12], [90, 32], [10, 30]]


def test_upright_text_is_turned():
    image = np.zeros((200, 200, 3), np.uint8)
    box = np.array([[10, 10], [30, 10], [30, 110], [10, 110]], np.float32)

    assert cut_out(image, box).shape == (20, 100, 3)


def test_the_processor_is_used_when_the_card_fails(monkeypatch):
    tried = []

    def load(self, provider):
        tried.append(provider)
        if provider == "DmlExecutionProvider":
            raise RuntimeError("no card")

    config = {"PostProcess": {"thresh": "0.2", "box_thresh": "0.4", "unclip_ratio": "1.4", "character_dict": ["a"]}, "label_list": []}
    monkeypatch.setattr(Engine, "_config", lambda self, model: config)
    monkeypatch.setattr(Engine, "_load", load)

    assert Engine(None).device == "cpu"
    assert tried == ["DmlExecutionProvider", "CPUExecutionProvider"]
