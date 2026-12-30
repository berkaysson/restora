"""The three models on ONNX Runtime: find lines, read them, find the layout.

DirectML runs them on any DirectX 12 graphics card (AMD, NVIDIA, Intel). It
compiles every input shape on first use, so inputs are padded to a few sizes.
"""

import logging
import math
from pathlib import Path
from typing import List, Tuple

import cv2
import numpy as np
import onnxruntime as ort
import yaml
from PIL import Image

from .models import DETECTION, LAYOUT, RECOGNITION

log = logging.getLogger(__name__)

LINE_HEIGHT = 48
LINE_BATCH = 8
LINE_WIDTHS = (320, 480, 640, 800, 960, 1280, 1920, 3200)

#: Lines are searched on a page of at most this side, padded to a multiple of the step.
MAX_SIDE = 2048
SIDE_STEP = 256

LAYOUT_SIDE = 800
LAYOUT_CONFIDENCE = 0.5

#: Turkish and English text. The model knows every Latin script and otherwise
#: takes poorly printed letters for look-alikes such as ū, ł or ș.
LETTERS = {chr(code) for code in range(32, 127)} | set("ığşİçöüĞŞÇÖÜâîûÂÎÛ“”’‘—–…©•°€")

Line = Tuple[str, float, List[List[float]]]
Block = Tuple[str, float, List[float]]


class Engine:
    def __init__(self, folder: Path, use_gpu: bool = True):
        self._folder = folder
        detection = self._config(DETECTION)["PostProcess"]
        self._pixel_threshold = float(detection["thresh"])
        self._box_threshold = float(detection["box_thresh"])
        self._unclip = float(detection["unclip_ratio"])
        # Class 0 is "no letter"; the space comes after the dictionary.
        self._letters = ["", *self._config(RECOGNITION)["PostProcess"]["character_dict"], " "]
        self._unwanted = np.array([letter != "" and letter not in LETTERS for letter in self._letters])
        self._layout_labels = self._config(LAYOUT)["label_list"]

        self.device = "cpu"
        if use_gpu:
            try:
                self._load("DmlExecutionProvider")
                self.read(Image.new("RGB", (400, 400), "white"))
                self.device = "directml"
                return
            except Exception as error:  # no DirectX 12 card, or a driver problem
                log.warning("The graphics card cannot be used (%s); reading on the processor", error)
        self._load("CPUExecutionProvider")

    def _config(self, model: str) -> dict:
        # BaseLoader keeps every entry of the dictionary a string.
        return yaml.load((self._folder / model / "inference.yml").read_text("utf-8"), yaml.BaseLoader)

    def _load(self, provider: str) -> None:
        def session(model: str) -> ort.InferenceSession:
            options = ort.SessionOptions()
            options.log_severity_level = 3
            providers: list = [provider]
            if provider == "DmlExecutionProvider":
                options.enable_mem_pattern = False  # DirectML does not support it
                # The fast card of a laptop with two, and never a software renderer.
                choice = {"performance_preference": "high_performance", "device_filter": "gpu"}
                providers = [(provider, choice), "CPUExecutionProvider"]
            loaded = ort.InferenceSession(str(self._folder / model / "inference.onnx"), options, providers=providers)
            if loaded.get_providers()[0] != provider:  # it falls back without an error
                raise RuntimeError(f"{provider} is not available")
            return loaded

        self._detection, self._recognition, self._layout = map(session, (DETECTION, RECOGNITION, LAYOUT))

    # -- page ------------------------------------------------------------------

    def read(self, page: Image.Image) -> Tuple[List[Line], List[Block]]:
        """The lines (in no particular order) and the layout blocks in reading order."""
        image = np.asarray(page.convert("RGB"))[:, :, ::-1].copy()  # the models expect BGR
        boxes = self.find_lines(image)
        texts = self.read_lines([cut_out(image, box) for box in boxes])
        lines = [(text, score, box.tolist()) for box, (text, score) in zip(boxes, texts) if text.strip()]
        return lines, self.find_layout(image)

    def warm_up(self) -> None:
        """Run the common input shapes once: an A4 page as the app renders it, and lines."""
        self.read(Image.new("RGB", (1786, 2526), "white"))
        for width in LINE_WIDTHS[:6]:
            self._recognition.run(None, {"x": np.zeros((LINE_BATCH, 3, LINE_HEIGHT, width), np.float32)})

    # -- lines -----------------------------------------------------------------

    def find_lines(self, image: np.ndarray) -> List[np.ndarray]:
        """Corners of each line, from the top left clockwise, in page pixels."""
        height, width = image.shape[:2]
        scale = min(1.0, MAX_SIDE / max(height, width))
        if scale < 1:
            image = cv2.resize(image, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        h, w = image.shape[:2]
        padded = np.zeros((math.ceil(h / SIDE_STEP) * SIDE_STEP, math.ceil(w / SIDE_STEP) * SIDE_STEP, 3), np.uint8)
        padded[:h, :w] = image
        x = (padded.astype(np.float32) / 255 - (0.485, 0.456, 0.406)) / (0.229, 0.224, 0.225)
        x = x.transpose(2, 0, 1)[None].astype(np.float32)
        found = self._detection.run(None, {"x": x})[0][0, 0][:h, :w]
        return [
            np.clip(box / scale, 0, (width - 1, height - 1)).astype(np.float32)
            for box in self._boxes(found)
        ]

    def _boxes(self, found: np.ndarray) -> List[np.ndarray]:
        contours, _ = cv2.findContours(
            (found > self._pixel_threshold).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE
        )
        boxes = []
        for contour in contours:
            center, (w, h), angle = cv2.minAreaRect(contour)
            if min(w, h) < 3:
                continue
            left, top, box_width, box_height = cv2.boundingRect(contour)
            mask = np.zeros((box_height, box_width), np.uint8)
            corners = cv2.boxPoints((center, (w, h), angle)) - (left, top)
            cv2.fillPoly(mask, [corners.astype(np.int32)], 1)
            if cv2.mean(found[top : top + box_height, left : left + box_width], mask)[0] < self._box_threshold:
                continue
            # The model marks the core of a line; grow it to the whole letters.
            grow = w * h * self._unclip / (w + h)
            boxes.append(clockwise(cv2.boxPoints((center, (w + grow, h + grow), angle))))
        return boxes

    def read_lines(self, images: List[np.ndarray]) -> List[Tuple[str, float]]:
        """Text and mean letter confidence of each line image."""
        by_width: dict = {}
        for index, image in enumerate(images):
            width = min(math.ceil(LINE_HEIGHT * image.shape[1] / image.shape[0]), LINE_WIDTHS[-1])
            padded = next(size for size in LINE_WIDTHS if width <= size)
            by_width.setdefault(padded, []).append((index, width))
        results = [("", 0.0)] * len(images)
        for padded, items in by_width.items():
            for start in range(0, len(items), LINE_BATCH):
                batch = items[start : start + LINE_BATCH]
                x = np.zeros((LINE_BATCH, 3, LINE_HEIGHT, padded), np.float32)
                for row, (index, width) in enumerate(batch):
                    line = cv2.resize(images[index], (width, LINE_HEIGHT)).astype(np.float32)
                    x[row, :, :, :width] = line.transpose(2, 0, 1) / 127.5 - 1
                scores = self._recognition.run(None, {"x": x})[0]
                for row, (index, _) in enumerate(batch):
                    results[index] = self._decode(scores[row])
        return results

    def _decode(self, scores: np.ndarray) -> Tuple[str, float]:
        scores = np.where(self._unwanted, 0, scores)
        best = scores.argmax(1)
        # One letter spans several steps; "no letter" separates double letters.
        keep = (best != 0) & np.insert(best[1:] != best[:-1], 0, True)
        if not keep.any():
            return "", 0.0
        return "".join(self._letters[i] for i in best[keep]), float(scores.max(1)[keep].mean())

    # -- layout ----------------------------------------------------------------

    def find_layout(self, image: np.ndarray) -> List[Block]:
        height, width = image.shape[:2]
        resized = cv2.resize(image, (LAYOUT_SIDE, LAYOUT_SIDE), interpolation=cv2.INTER_CUBIC)[:, :, ::-1]
        rows = self._layout.run(
            None,
            {
                "im_shape": np.array([[LAYOUT_SIDE, LAYOUT_SIDE]], np.float32),
                "image": (resized.astype(np.float32) / 255).transpose(2, 0, 1)[None],
                "scale_factor": np.array([[LAYOUT_SIDE / height, LAYOUT_SIDE / width]], np.float32),
            },
        )[0]
        # label, confidence, x1, y1, x2, y2, place in the reading order
        rows = sorted((row for row in rows if row[1] >= LAYOUT_CONFIDENCE), key=lambda row: row[6])
        return [(self._layout_labels[int(r[0])], float(r[1]), [float(v) for v in r[2:6]]) for r in rows]


def clockwise(corners: np.ndarray) -> np.ndarray:
    """Top left, top right, bottom right, bottom left."""
    by_x = corners[np.argsort(corners[:, 0], kind="stable")]
    left, right = (side[np.argsort(side[:, 1])] for side in (by_x[:2], by_x[2:]))
    return np.array([left[0], right[0], right[1], left[1]], np.float32)


def cut_out(image: np.ndarray, box: np.ndarray) -> np.ndarray:
    """The line inside ``box``, straightened; upright text is turned on its side."""

    def length(a: int, b: int) -> float:
        return float(np.linalg.norm(box[a] - box[b]))

    width = max(1, int(max(length(0, 1), length(2, 3))))
    height = max(1, int(max(length(0, 3), length(1, 2))))
    target = np.array([[0, 0], [width, 0], [width, height], [0, height]], np.float32)
    line = cv2.warpPerspective(
        image,
        cv2.getPerspectiveTransform(box, target),
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return np.rot90(line) if height / width >= 1.5 else line
