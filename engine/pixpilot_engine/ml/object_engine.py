"""目标检测引擎（YOLOv10n ONNX，onnxruntime + CoreML）。Pro 模型包能力之一。

对选片的价值：
  · 主体识别 —— 最大目标的类别/占比（补充人脸之外的主体，如宠物/食物/车/建筑）
  · 主体过小 —— 主目标占画面比例过低
  · 背景杂乱 —— 画面中分散的物体数量（需求文档 3.2「背景杂乱 = 目标数量统计」）
YOLOv10 无需 NMS，输出已去重 [1,300,6]=(x1,y1,x2,y2,score,cls)。纯 onnxruntime，无额外依赖。
"""

from __future__ import annotations

import contextlib
import threading
from pathlib import Path

import numpy as np
from PIL import Image

MODEL_FILE = "yolov10n.onnx"
INPUT = 640
MODEL_NAME = "YOLOv10n 目标检测"

COCO = [
    "person",
    "bicycle",
    "car",
    "motorcycle",
    "airplane",
    "bus",
    "train",
    "truck",
    "boat",
    "traffic light",
    "fire hydrant",
    "stop sign",
    "parking meter",
    "bench",
    "bird",
    "cat",
    "dog",
    "horse",
    "sheep",
    "cow",
    "elephant",
    "bear",
    "zebra",
    "giraffe",
    "backpack",
    "umbrella",
    "handbag",
    "tie",
    "suitcase",
    "frisbee",
    "skis",
    "snowboard",
    "sports ball",
    "kite",
    "baseball bat",
    "baseball glove",
    "skateboard",
    "surfboard",
    "tennis racket",
    "bottle",
    "wine glass",
    "cup",
    "fork",
    "knife",
    "spoon",
    "bowl",
    "banana",
    "apple",
    "sandwich",
    "orange",
    "broccoli",
    "carrot",
    "hot dog",
    "pizza",
    "donut",
    "cake",
    "chair",
    "couch",
    "potted plant",
    "bed",
    "dining table",
    "toilet",
    "tv",
    "laptop",
    "mouse",
    "remote",
    "keyboard",
    "cell phone",
    "microwave",
    "oven",
    "toaster",
    "sink",
    "refrigerator",
    "book",
    "clock",
    "vase",
    "scissors",
    "teddy bear",
    "hair drier",
    "toothbrush",
]
# 常作为主体/前景的类别（用于主体过小判断时排除纯背景物）
SUBJECTY = set(range(0, 24)) | {26, 27, 28, 36, 37, 38, 41, 42, 45, 46, 47, 48, 49, 53, 55, 56, 75}


class ObjectEngine:
    def __init__(self, obj_dir: Path):
        self.dir = Path(obj_dir)
        self._lock = threading.Lock()
        self._run_lock = threading.Lock()
        self._serialize = True  # 仅 CoreML 需要串行；CPU/CUDA 的 Run 线程安全
        self._sess = None
        self._loaded = False
        self._providers: list[str] = []
        self._error: str | None = None

    def files_ready(self) -> bool:
        return (self.dir / MODEL_FILE).exists()

    def available(self) -> bool:
        return self.files_ready() and self._ensure_loaded()

    def provider_label(self) -> str:
        if any("CoreML" in p for p in self._providers):
            return "CoreML (Apple GPU)"
        return "CPU" if self._providers else "未加载"

    def _ensure_loaded(self) -> bool:
        if self._loaded:
            return self._sess is not None
        with self._lock:
            if self._loaded:
                return self._sess is not None
            self._loaded = True
            try:
                import onnxruntime as ort

                provs = [
                    p
                    for p in ("CoreMLExecutionProvider", "CUDAExecutionProvider", "CPUExecutionProvider")
                    if p in ort.get_available_providers()
                ] or None
                self._sess = ort.InferenceSession(str(self.dir / MODEL_FILE), providers=provs)
                self._providers = self._sess.get_providers()
                self._serialize = any("CoreML" in p for p in self._providers)
                self._in = self._sess.get_inputs()[0].name
                print(f"[object] 已加载 {MODEL_NAME} · {self.provider_label()}", flush=True)
            except Exception as e:
                self._error = f"目标检测加载失败: {e}"
                self._sess = None
                print(f"[object] {self._error}", flush=True)
        return self._sess is not None

    def _preprocess(self, img: Image.Image):
        rgb = img.convert("RGB")
        w0, h0 = rgb.size
        scale = min(INPUT / w0, INPUT / h0)
        nw, nh = max(1, round(w0 * scale)), max(1, round(h0 * scale))
        canvas = Image.new("RGB", (INPUT, INPUT), (114, 114, 114))
        canvas.paste(rgb.resize((nw, nh), Image.BILINEAR), (0, 0))
        arr = np.asarray(canvas, dtype=np.float32) / 255.0
        blob = arr.transpose(2, 0, 1)[None]
        return blob, scale, (w0, h0)

    def detect(self, img: Image.Image, conf: float = 0.35) -> list[dict]:
        if not self.available():
            return []
        blob, scale, (w0, h0) = self._preprocess(img)
        ctx = self._run_lock if self._serialize else contextlib.nullcontext()
        with ctx:
            out = self._sess.run(None, {self._in: blob})[0]
        dets = out[0]  # [300,6]
        img_area = float(w0 * h0) or 1.0
        res = []
        for x1, y1, x2, y2, score, cls in dets:
            if score < conf:
                continue
            ox1, oy1, ox2, oy2 = x1 / scale, y1 / scale, x2 / scale, y2 / scale
            ar = max(0.0, (ox2 - ox1)) * max(0.0, (oy2 - oy1)) / img_area
            ci = int(cls)
            res.append(
                {
                    "label": COCO[ci] if 0 <= ci < len(COCO) else str(ci),
                    "cls": ci,
                    "score": round(float(score), 3),
                    "area_ratio": round(float(ar), 4),
                    "subjecty": ci in SUBJECTY,
                }
            )
        res.sort(key=lambda d: d["area_ratio"], reverse=True)
        return res

    def analyze(self, img: Image.Image) -> dict | None:
        if not self.available():
            return None
        dets = self.detect(img)
        if not dets:
            return {"count": 0, "objects": []}
        subjects = [d for d in dets if d["subjecty"]]
        main = (subjects or dets)[0]
        # 背景杂乱：去掉主体后，仍有较多“分散的中小物体”
        distractors = [d for d in dets if d is not main and 0.005 <= d["area_ratio"] <= 0.25]
        return {
            "count": len(dets),
            "person_count": sum(1 for d in dets if d["cls"] == 0),
            "main_label": main["label"],
            "main_ratio": main["area_ratio"],
            "distractor_count": len(distractors),
            "cluttered": len(distractors) >= 6,
            "objects": dets[:10],
        }

    def error(self) -> str | None:
        return self._error
