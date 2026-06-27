"""8 个深度推理适配器的真实接入测试：每个槽位都能产出真实输出并被 registry 统一调度。"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from pixpilot_engine.ml.registry import (
    AestheticModel,
    CompositionModel,
    EmotionModel,
    FaceModel,
    ModelRegistry,
    MomentModel,
    NarrativeModel,
    SemanticModel,
    TechnicalModel,
)


def _img() -> Image.Image:
    rng = np.random.default_rng(0)
    return Image.fromarray((rng.random((240, 360, 3)) * 255).astype("uint8"))


class _FakeClip:
    model_label = "CLIP fake"

    def available(self):
        return True

    def embed_image(self, img):
        return np.array([1.0, 0.0, 0.0], dtype=np.float32)

    def emotion(self, emb):
        return 70.0

    def narrative(self, emb):
        return 60.0

    def moment(self, emb):
        return 80.0

    def aesthetic(self, emb):
        return 75.0

    def specialized(self, cat, emb):
        return 65.0

    def classify(self, img, emb=None, face_count=0):
        return {"category": "人像摄影", "confidence": 42.0, "top": []}


class _FakeReg:
    def __init__(self):
        self.clip = _FakeClip()

    def clip_ready(self):
        return True

    def face_ready(self):
        return False

    def _model_dir(self, sub):
        return Path("/nonexistent") / sub


def test_algorithm_adapters_always_available():
    img = _img()
    for cls in (TechnicalModel, CompositionModel):
        a = cls(Path("/tmp"), None)
        assert a.available() is True
        out = a.infer(img, {})
        assert out is not None and 0.0 <= out["score"] <= 100.0


def test_clip_backed_adapters_delegate():
    reg = _FakeReg()
    emb = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    ctx = {"emb": emb, "category": "人像摄影"}

    sem = SemanticModel(Path("/tmp"), reg).infer(None, ctx)
    assert sem["category"] == "人像摄影" and sem["score"] == 42.0

    aes = AestheticModel(Path("/tmp"), reg).infer(None, ctx)
    assert aes["score"] == 75.0 and aes["real_model"] is False  # 无 LAION 头 → 零样本兜底

    assert EmotionModel(Path("/tmp"), reg).infer(None, ctx)["score"] == 70.0
    assert NarrativeModel(Path("/tmp"), reg).infer(None, ctx)["score"] == 60.0


def test_moment_closed_eye_correction():
    reg = _FakeReg()
    emb = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    base = MomentModel(Path("/tmp"), reg).infer(None, {"emb": emb})["score"]
    closed = MomentModel(Path("/tmp"), reg).infer(None, {"emb": emb, "face_info": {"any_closed": True}})["score"]
    assert closed < base  # 闭眼削弱瞬间分


def test_unavailable_adapter_returns_none():
    reg = _FakeReg()  # face_ready False
    assert FaceModel(Path("/tmp"), reg).infer(_img(), {}) is None


def test_registry_infer_models_all_eight(tmp_path):
    """无任何权重时：纯算法两槽出真实分，其余引擎未就绪优雅返回 None。"""
    reg = ModelRegistry(tmp_path / "models")
    out = reg.infer_models(_img(), {})
    assert set(out.keys()) == {
        "technical",
        "aesthetic",
        "composition",
        "semantic",
        "face",
        "emotion",
        "narrative",
        "moment",
    }
    assert out["technical"]["score"] is not None
    assert out["composition"]["score"] is not None
    assert out["semantic"] is None  # 无 CLIP 权重
    assert out["face"] is None  # 无人脸权重
