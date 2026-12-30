"""PP-OCRv6 + PP-DocLayoutV3 on ONNX Runtime: read page images, save lines and timings.

A trial, not a worker: it answers whether these models are good and fast
enough. Input shapes are padded to a few fixed sizes because DirectML compiles
every new shape the first time it sees it.

    python run_ppocr.py MODELS_DIR OUT.json --size medium --device gpu PAGE.png ...
"""

import argparse
import json
import math
import time
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
import yaml

from usage import process_usage

REC_BATCH = 8
REC_WIDTHS = (320, 480, 640, 800, 960, 1280, 1920, 3200)
DET_STEP = 256
#: Letters of Turkish and English text; the models know many more (ū, ł, ș ...)
TR_EN = {chr(i) for i in range(32, 127)} | set("ığşİçöüĞŞÇÖÜâîûÂÎÛ“”’‘—–…©•°€")


class PPOcr:
    def __init__(self, models: Path, size: str, device: str, rec: str = "", tr_en: bool = False) -> None:
        rec = rec or f"PP-OCRv6_{size}_rec_onnx"

        def session(name: str) -> ort.InferenceSession:
            options = ort.SessionOptions()
            providers = ["CPUExecutionProvider"]
            if device == "gpu":
                options.enable_mem_pattern = False  # required by DirectML
                providers.insert(0, "DmlExecutionProvider")
            loaded = ort.InferenceSession(str(models / name / "inference.onnx"), options, providers=providers)
            assert loaded.get_providers()[0] == providers[0], loaded.get_providers()
            return loaded

        def config(name: str) -> dict:
            # BaseLoader keeps every dictionary entry a string
            return yaml.load((models / name / "inference.yml").read_text("utf-8"), yaml.BaseLoader)

        self.det = session(f"PP-OCRv6_{size}_det_onnx")
        self.rec = session(rec)
        self.layout = session("PP-DocLayoutV3_onnx")
        post = config(f"PP-OCRv6_{size}_det_onnx")["PostProcess"]
        self.thresh = float(post["thresh"])
        self.box_thresh = float(post["box_thresh"])
        self.unclip = float(post["unclip_ratio"])
        self.chars = ["", *config(rec)["PostProcess"]["character_dict"], " "]
        self.banned = np.array([tr_en and c != "" and c not in TR_EN for c in self.chars])
        self.labels = config("PP-DocLayoutV3_onnx")["label_list"]

    def warm_up(self) -> None:
        for width in REC_WIDTHS[:6]:
            self.rec.run(None, {"x": np.zeros((REC_BATCH, 3, 48, width), np.float32)})
        self.read(np.full((1100, 760, 3), 255, np.uint8))

    def detect(self, image: np.ndarray) -> list:
        height, width = image.shape[:2]
        canvas = np.zeros((math.ceil(height / DET_STEP) * DET_STEP, math.ceil(width / DET_STEP) * DET_STEP, 3), np.uint8)
        canvas[:height, :width] = image
        x = (canvas.astype(np.float32) / 255 - (0.485, 0.456, 0.406)) / (0.229, 0.224, 0.225)
        prob = self.det.run(None, {"x": x.transpose(2, 0, 1)[None].astype(np.float32)})[0][0, 0][:height, :width]
        contours, _ = cv2.findContours((prob > self.thresh).astype(np.uint8), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
        boxes = []
        for contour in contours:
            (cx, cy), (w, h), angle = cv2.minAreaRect(contour)
            if min(w, h) < 3:
                continue
            x0, y0, bw, bh = cv2.boundingRect(contour)
            mask = np.zeros((bh, bw), np.uint8)
            corners = cv2.boxPoints(((cx, cy), (w, h), angle))
            cv2.fillPoly(mask, [(corners - (x0, y0)).astype(np.int32)], 1)
            if cv2.mean(prob[y0:y0 + bh, x0:x0 + bw], mask)[0] < self.box_thresh:
                continue
            grow = 2 * w * h * self.unclip / (2 * (w + h))  # both sides
            quad = cv2.boxPoints(((cx, cy), (w + grow, h + grow), angle))
            quad = quad[np.argsort(quad[:, 0], kind="stable")]
            left, right = quad[:2], quad[2:]
            left, right = left[np.argsort(left[:, 1])], right[np.argsort(right[:, 1])]
            quad = np.array([left[0], right[0], right[1], left[1]], np.float32)
            quad[:, 0] = quad[:, 0].clip(0, width - 1)
            quad[:, 1] = quad[:, 1].clip(0, height - 1)
            boxes.append(quad)
        return boxes

    @staticmethod
    def crop(image: np.ndarray, quad: np.ndarray) -> np.ndarray:
        w = max(1, int(max(np.linalg.norm(quad[0] - quad[1]), np.linalg.norm(quad[2] - quad[3]))))
        h = max(1, int(max(np.linalg.norm(quad[0] - quad[3]), np.linalg.norm(quad[1] - quad[2]))))
        target = np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float32)
        out = cv2.warpPerspective(image, cv2.getPerspectiveTransform(quad, target), (w, h),
                                  flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
        return np.rot90(out) if h / w >= 1.5 else out

    def recognize(self, crops: list) -> list:
        groups = {}
        for index, crop in enumerate(crops):
            width = min(math.ceil(48 * crop.shape[1] / crop.shape[0]), REC_WIDTHS[-1])
            bucket = next(b for b in REC_WIDTHS if width <= b)
            groups.setdefault(bucket, []).append((index, width))
        results = [("", 0.0)] * len(crops)
        for bucket, items in groups.items():
            for start in range(0, len(items), REC_BATCH):
                part = items[start:start + REC_BATCH]
                x = np.zeros((REC_BATCH, 3, 48, bucket), np.float32)
                for row, (index, width) in enumerate(part):
                    resized = cv2.resize(crops[index], (width, 48)).astype(np.float32)
                    x[row, :, :, :width] = resized.transpose(2, 0, 1) / 127.5 - 1
                probs = self.rec.run(None, {"x": x})[0]
                if self.banned.any():
                    probs = np.where(self.banned, 0, probs)
                ids, scores = probs.argmax(2), probs.max(2)
                for row, (index, _) in enumerate(part):
                    keep = (ids[row] != 0) & np.insert(ids[row][1:] != ids[row][:-1], 0, True)
                    if keep.any():
                        results[index] = ("".join(self.chars[i] for i in ids[row][keep]), float(scores[row][keep].mean()))
        return results

    def find_layout(self, image: np.ndarray) -> list:
        height, width = image.shape[:2]
        rgb = cv2.cvtColor(cv2.resize(image, (800, 800), interpolation=cv2.INTER_CUBIC), cv2.COLOR_BGR2RGB)
        rows = self.layout.run(None, {
            "im_shape": np.array([[800, 800]], np.float32),
            "image": (rgb.astype(np.float32) / 255).transpose(2, 0, 1)[None],
            "scale_factor": np.array([[800 / height, 800 / width]], np.float32),
        })[0]
        rows = sorted((r for r in rows if r[1] >= 0.5), key=lambda r: r[6])
        return [{"label": self.labels[int(r[0])], "confidence": float(r[1]), "bbox": [float(v) for v in r[2:6]],
                 "position": i} for i, r in enumerate(rows)]

    def read(self, image: np.ndarray) -> dict:
        t0 = time.perf_counter()
        boxes = self.detect(image)
        t1 = time.perf_counter()
        texts = self.recognize([self.crop(image, box) for box in boxes])
        t2 = time.perf_counter()
        layout = self.find_layout(image)
        t3 = time.perf_counter()
        lines = [{"text": text, "confidence": score, "polygon": box.tolist(),
                  "bbox": [*map(float, box.min(0)), *map(float, box.max(0))]}
                 for box, (text, score) in zip(boxes, texts) if text.strip()]
        return {"text_lines": lines, "layout_blocks": layout,
                "seconds": {"det": t1 - t0, "rec": t2 - t1, "layout": t3 - t2, "total": t3 - t0}}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("models", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("pages", type=Path, nargs="+")
    parser.add_argument("--size", choices=("small", "medium"), default="medium")
    parser.add_argument("--device", choices=("gpu", "cpu"), default="gpu")
    parser.add_argument("--rec", default="", help="another recognition model folder, e.g. latin_PP-OCRv5_mobile_rec_onnx")
    parser.add_argument("--tr-en", action="store_true", help="read only Turkish and English letters")
    args = parser.parse_args()
    start = time.perf_counter()
    engine = PPOcr(args.models, args.size, args.device, args.rec, args.tr_en)
    engine.warm_up()
    result = {"engine": f"ppocrv6-{args.size}-{args.device}" + (f"+{args.rec}" if args.rec else "") + ("+tr-en" if args.tr_en else ""), "startup": time.perf_counter() - start, "pages": {}}
    for page in args.pages:
        image = cv2.imdecode(np.fromfile(page, np.uint8), cv2.IMREAD_COLOR)
        result["pages"][page.stem] = engine.read(image)
    result["usage"] = process_usage()
    args.out.write_text(json.dumps(result, ensure_ascii=False), "utf-8")
    totals = [p["seconds"]["total"] for p in result["pages"].values()]
    print(result["engine"], f"startup {result['startup']:.1f}s", "pages", [round(t, 2) for t in totals], result["usage"])


if __name__ == "__main__":
    main()
