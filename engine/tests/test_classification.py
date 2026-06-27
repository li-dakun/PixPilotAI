"""智能分类：人脸先验改判的确定性单元测试（用合成 bank，不需真实模型）。"""

from __future__ import annotations

import numpy as np

from pixpilot_engine.ml import clip_engine
from pixpilot_engine.ml.clip_engine import CLIPEngine


def _engine_with_bank(cat_names, cat_emb) -> CLIPEngine:
    """构造一个跳过 ONNX、直接喂入类别 embedding 银行的 CLIP 引擎。"""
    eng = CLIPEngine("/nonexistent")
    eng._loaded = True
    eng._sess = object()  # 占位：available() 看 files_ready，这里直接绕过用 _bank
    eng._bank = {"cat_emb": cat_emb.astype(np.float32)}
    eng._cat_names = list(cat_names)
    # 让 available() 返回 True：直接打桩
    eng.available = lambda: True  # type: ignore[assignment]
    return eng


CATS = ["人像摄影", "风景摄影", "产品摄影", "美食摄影"]


def test_confident_prediction_returns_category():
    # 与「风景」高度对齐的图像向量 → 明确判风景。
    cat_emb = np.eye(4, dtype=np.float32)  # 4 类正交单位向量
    eng = _engine_with_bank(CATS, cat_emb)
    emb = np.array([0.05, 0.99, 0.05, 0.05], dtype=np.float32)
    emb /= np.linalg.norm(emb)
    out = eng.classify(None, emb)
    assert out["category"] == "风景摄影"


def test_low_confidence_still_returns_best_category():
    # 与多类几乎等距也不弃权：直接返回最高分门类（选片不引入「待确认」桶）。
    cat_emb = np.eye(4, dtype=np.float32)
    eng = _engine_with_bank(CATS, cat_emb)
    emb = np.array([0.5, 0.51, 0.5, 0.5], dtype=np.float32)
    emb /= np.linalg.norm(emb)
    out = eng.classify(None, emb)
    assert out["category"] == "风景摄影"  # 第二维最高
    assert "uncertain" not in out


def test_face_prior_rescues_person_from_product():
    # 图像略偏「产品」，但「人像」紧随其后；检测到人脸 → 改判人像。
    cat_emb = np.eye(4, dtype=np.float32)
    eng = _engine_with_bank(CATS, cat_emb)
    emb = np.array([0.62, 0.05, 0.66, 0.05], dtype=np.float32)  # 产品(2) 略高于 人像(0)
    emb /= np.linalg.norm(emb)
    no_face = eng.classify(None, emb, face_count=0)
    with_face = eng.classify(None, emb, face_count=2)
    assert no_face["category"] == "产品摄影"
    assert with_face["category"] == "人像摄影"


def test_build_text_bank_signature_carries_label():
    # 仅校验签名与默认值（不触发 ONNX 加载）。
    import inspect

    sig = inspect.signature(clip_engine.build_text_bank)
    assert "model_label" in sig.parameters
    assert sig.parameters["model_label"].default == clip_engine.MODEL_NAME
