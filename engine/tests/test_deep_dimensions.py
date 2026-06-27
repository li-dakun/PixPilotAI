"""深度软维度（情绪 / 叙事 / 决定性瞬间）的确定性单元测试，无需真实模型。"""

from __future__ import annotations

import numpy as np

from pixpilot_engine.domain import scoring
from pixpilot_engine.ml.clip_engine import CLIPEngine


def _engine_with_anchors(good_vec, bad_vec) -> CLIPEngine:
    """构造一个跳过 ONNX、直接喂入锚点的 CLIP 引擎。"""
    eng = CLIPEngine("/nonexistent")
    eng._loaded = True
    eng._sess = object()
    eng.available = lambda: True  # type: ignore[assignment]
    g = np.array([good_vec], dtype=np.float32)
    b = np.array([bad_vec], dtype=np.float32)
    eng._anchor = {"emo": (g, b), "narr": (g, b), "moment": (g, b)}
    return eng


def test_anchor_methods_return_0_100():
    eng = _engine_with_anchors([1.0, 0.0, 0.0], [0.0, 1.0, 0.0])
    # 与 good 锚点对齐的图像向量 → 高分
    emb = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    for fn in (eng.emotion, eng.narrative, eng.moment):
        s = fn(emb)
        assert s is not None and 0.0 <= s <= 100.0
        assert s > eng.ANCHOR_CENTER  # 偏向 good → 高于中心


def test_anchor_methods_none_when_bank_lacks_anchors():
    eng = _engine_with_anchors([1.0, 0.0, 0.0], [0.0, 1.0, 0.0])
    eng._anchor = {"emo": None, "narr": None, "moment": None}  # 旧 bank 无锚点
    emb = np.array([1.0, 0.0, 0.0], dtype=np.float32)
    assert eng.emotion(emb) is None
    assert eng.narrative(emb) is None
    assert eng.moment(emb) is None


class _FakeClip:
    model_label = "CLIP test"

    def emotion(self, emb):
        return 80.0

    def narrative(self, emb):
        return 60.0

    def moment(self, emb):
        return 70.0


def test_soft_dimensions_written_and_weighted():
    result = {"pipeline": {}}
    soft = scoring._apply_soft_dimensions(result, _FakeClip(), None, "portrait", face_info=None)
    # portrait 权重 emotion .6 / narrative .2 / moment .2
    assert abs(soft - (80 * 0.6 + 60 * 0.2 + 70 * 0.2)) < 0.01
    assert result["emotion"]["score"] == 80.0
    assert result["narrative"]["score"] == 60.0
    assert result["moment"]["score"] == 70.0
    assert result["pipeline"]["emotion_score"] == 80.0


def test_soft_dimensions_none_when_anchors_missing():
    class _NoAnchorClip:
        def emotion(self, emb):
            return None

        def narrative(self, emb):
            return None

        def moment(self, emb):
            return None

    result = {"pipeline": {}}
    assert scoring._apply_soft_dimensions(result, _NoAnchorClip(), None, "portrait", None) is None
    assert "emotion" not in result


def test_closed_eyes_penalize_moment():
    result = {"pipeline": {}}
    base = scoring._apply_soft_dimensions(result, _FakeClip(), None, "sports", face_info=None)
    open_moment = result["moment"]["score"]
    result2 = {"pipeline": {}}
    scoring._apply_soft_dimensions(result2, _FakeClip(), None, "sports", face_info={"any_closed": True})
    assert result2["moment"]["score"] < open_moment  # 闭眼 → 瞬间分被削弱
    assert base is not None
