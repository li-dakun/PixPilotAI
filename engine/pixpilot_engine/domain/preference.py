"""用户偏好学习（纯 numpy 逻辑回归，本地运行，无需下载模型）。

文档第六章用 LightGBM 学「照片特征 + 用户行为 → 用户喜欢概率」；当前环境
LightGBM 缺 libomp 不可用，这里用等价的纯 numpy 逻辑回归实现：
  特征 = 照片的 V2.0 评分维度（技术/构图/审美各子项）
  标签 = 用户行为（收藏 / 精选 = 正样本；废弃 = 负样本）
  输出 = 各维度偏好权重（学到你看重什么）+ 每张照片的「喜欢概率」（推荐排序用）
对应文档目标：自动学习选片习惯、自动优化评分权重、推荐你会喜欢的照片。
"""

from __future__ import annotations

import numpy as np

# 特征：(评分层, 子项键, 中文名) —— 与 scoring.py 的输出对齐
FEATURE_SPEC = [
    ("technical", "sharpness", "清晰度"),
    ("technical", "exposure", "曝光"),
    ("technical", "color", "色彩"),
    ("technical", "white_balance", "白平衡"),
    ("technical", "noise", "噪点"),
    ("technical", "dynamic_range", "动态范围"),
    ("composition", "subject", "主体突出"),
    ("composition", "balance", "视觉平衡"),
    ("composition", "guide", "引导关系"),
    ("composition", "space", "空间利用"),
    ("composition", "layers", "层次感"),
    ("aesthetic", "color_aesthetic", "色彩美学"),
    ("aesthetic", "light", "光影美学"),
    ("aesthetic", "mood", "情绪氛围"),
    ("aesthetic", "style", "风格统一"),
    ("aesthetic", "creativity", "创意表达"),
]
CATEGORY_LABELS = [
    "人像摄影",
    "风景摄影",
    "花卉摄影",
    "街拍摄影",
    "婚礼摄影",
    "儿童摄影",
    "宠物摄影",
    "建筑摄影",
    "产品摄影",
    "美食摄影",
    "体育摄影",
]
EXTRA_LABELS = ["问题容忍度", "等级偏好"] + [f"偏好{c}" for c in CATEGORY_LABELS]
LABELS = [s[2] for s in FEATURE_SPEC] + EXTRA_LABELS
MIN_SAMPLES = 3  # 正负样本各至少这么多才训练

# 固定归一化（特征多为 0~100）：让权重在多次训练间可比、可累积、可迁移到新照片。
# 这是「保留之前学习、增量继续学」的前提——每次都用同一坐标系，旧权重才能当起点。
FIXED_MU, FIXED_SD = 50.0, 30.0
MODEL_VERSION = 2


def extract_features(detail: dict) -> list:
    """从解析后的评分 detail 提取特征向量（缺失维度填中性值 50）。"""
    feats = []
    for layer, key, _ in FEATURE_SPEC:
        sub = detail.get(layer) if detail else None
        v = sub.get(key) if isinstance(sub, dict) else None
        feats.append(float(v) if isinstance(v, (int, float)) else 50.0)
    problems = detail.get("problems") if isinstance(detail, dict) else None
    problem_penalty = detail.get("problem_penalty", 0) if isinstance(detail, dict) else 0
    problem_count = len(problems) if isinstance(problems, list) else 0
    feats.append(max(0.0, 100.0 - float(problem_penalty or 0) * 2.5 - problem_count * 6.0))
    grade_map = {"C": 35, "B": 55, "A": 70, "S": 82, "SS": 90, "SSS": 96, "SSS+": 100}
    feats.append(float(grade_map.get(detail.get("grade") if isinstance(detail, dict) else None, 50)))
    category = detail.get("category") if isinstance(detail, dict) else None
    feats.extend(100.0 if category == c else 0.0 for c in CATEGORY_LABELS)
    return feats


def train(samples: list, prior: dict | None = None) -> dict:
    """samples: [{"features": [...], "label": 0|1, "weight": float}]。

    prior 为上一次保存的模型 → 以它为起点「继续学习」（warm start），并用 L2 锚定旧权重，
    边拟合新标注边记住旧偏好，不会一标新的就忘了过去。这就是反复操作下的增量学习。
    """
    pos = sum(1 for s in samples if s["label"] == 1)
    neg = sum(1 for s in samples if s["label"] == 0)
    if pos < MIN_SAMPLES or neg < MIN_SAMPLES:
        return {"ok": False, "positive": pos, "negative": neg, "min": MIN_SAMPLES}

    x = np.array([s["features"] for s in samples], dtype=np.float64)
    y = np.array([s["label"] for s in samples], dtype=np.float64)
    sw = np.array([s.get("weight", 1.0) for s in samples], dtype=np.float64)
    sw = sw / (sw.mean() + 1e-6)
    xn = (x - FIXED_MU) / FIXED_SD  # 固定坐标系，旧权重可直接当起点

    n, d = xn.shape
    w0 = np.array(prior["w"], dtype=np.float64) if prior and len(prior.get("w", [])) == d else np.zeros(d)
    b0 = float(prior["b"]) if prior and "b" in prior else 0.0
    w = w0.copy()
    b = b0
    warm = prior is not None and np.any(w0 != 0)
    lr = 0.2 if warm else 0.3
    l2 = 1.0  # 普通 L2（防过拟合）
    anchor = 0.6 if warm else 0.0  # 锚定旧权重（记忆强度）
    epochs = 500 if warm else 800
    for _ in range(epochs):
        p = 1.0 / (1.0 + np.exp(-(xn @ w + b)))
        err = (p - y) * sw
        grad_w = xn.T @ err / n + l2 * w / n + anchor * (w - w0) / n
        grad_b = float(err.mean())
        w -= lr * grad_w
        b -= lr * grad_b

    p = 1.0 / (1.0 + np.exp(-(xn @ w + b)))
    acc = float(((p >= 0.5).astype(float) == y).mean())
    weights = sorted(
        ({"label": LABELS[i], "weight": round(float(w[i]), 3)} for i in range(d)),
        key=lambda it: abs(it["weight"]),
        reverse=True,
    )
    prior_seen = int(prior.get("samples_seen", 0)) if prior else 0
    return {
        "ok": True,
        "positive": pos,
        "negative": neg,
        "accuracy": round(acc, 3),
        "warm_start": bool(warm),
        "samples_seen": prior_seen + n,
        "model": {
            "w": w.tolist(),
            "b": float(b),
            "mu": [FIXED_MU] * d,
            "sd": [FIXED_SD] * d,
            "labels": list(LABELS),  # 存特征名，更新后可按名迁移，不丢已学权重
            "version": MODEL_VERSION,
            "samples_seen": prior_seen + n,
        },
        "weights": weights,
    }


def _migrate(m: dict) -> dict | None:
    """把旧版本 / 旧特征维度的模型按「特征名」重映射到当前特征空间。
    这样应用更新、增删评分维度后仍能继续用已学到的权重，不会被迫从零重学。"""
    w = m.get("w")
    if not isinstance(w, list) or not w:
        return None
    labels = m.get("labels")
    if labels == LABELS and len(w) == len(LABELS):
        return m
    if labels is None and len(w) == len(LABELS):
        m["labels"] = list(LABELS)  # 无标签但维度一致 → 视为当前顺序
        return m
    if isinstance(labels, list) and len(labels) == len(w):
        old = {lab: float(w[i]) for i, lab in enumerate(labels)}
        m["w"] = [old.get(lab, 0.0) for lab in LABELS]  # 按名迁移：保留旧维度、新增=0、移除丢弃
        m["mu"] = [FIXED_MU] * len(LABELS)
        m["sd"] = [FIXED_SD] * len(LABELS)
        m["labels"] = list(LABELS)
        m["migrated"] = True
        return m
    return None  # 无法安全迁移


def save_model(path, model: dict, meta: dict | None = None) -> None:
    """原子写入 + 备份：先写 .tmp 再 os.replace，最后留一份 .bak。
    避免应用退出/崩溃时正好写到一半把模型写坏，导致下次加载失败而从零重学。"""
    import json
    import os
    import shutil
    from pathlib import Path

    data = dict(model)
    data.setdefault("labels", list(LABELS))
    if meta:
        data["meta"] = meta
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False), "utf-8")
    os.replace(str(tmp), str(p))  # 原子替换，不会出现半截文件
    try:
        shutil.copy2(str(p), str(p.with_name(p.name + ".bak")))  # 备份，主文件损坏可回退
    except Exception:
        pass


def load_model(path) -> dict | None:
    """读模型：主文件损坏自动回退 .bak；按特征名迁移旧版本。
    确保退出 / 重启 / 更新后继续在已学基础上增量，而不是重新学习。"""
    import json
    from pathlib import Path

    p = Path(path)
    for cand in (p, p.with_name(p.name + ".bak")):
        if not cand.is_file():
            continue
        try:
            m = json.loads(cand.read_text("utf-8"))
        except Exception:
            continue  # 损坏 → 试备份
        if isinstance(m, dict) and m.get("w") and m.get("mu"):
            migrated = _migrate(m)
            if migrated is not None:
                return migrated
    return None


def predict(model: dict, features: list) -> float:
    w = np.array(model["w"])
    mu = np.array(model["mu"])
    sd = np.array(model["sd"])
    xn = (np.array(features, dtype=np.float64) - mu) / sd
    return float(1.0 / (1.0 + np.exp(-(xn @ w + model["b"]))))


def insights(weights: list) -> str:
    """把维度权重翻成一句人话的偏好画像。"""
    like = [w["label"] for w in weights[:3] if w["weight"] > 0.08]
    tolerant = [w["label"] for w in weights if w["weight"] < -0.08][:2]
    parts = []
    if like:
        parts.append("你偏好高" + "、".join(like))
    if tolerant:
        parts.append("对" + "、".join(tolerant) + "较宽容")
    return "；".join(parts) + "。" if parts else "偏好尚不明显，多标记一些收藏/废弃后会更准。"
