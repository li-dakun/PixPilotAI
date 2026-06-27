"""可动态配置的评分规则（三大质量维度及其子类型权重）。

默认值与 scoring.py 的内置权重保持一致；用户在「设置 → 评分规则」中调整后持久化到
``data_dir/scoring_rules.json``，新照片初评（compute_scores）与历史照片即时重算
（reblend_from_config）都读取这里。未自定义时返回 None 的判定通过 ``customized()``，
此时 scoring.py 仍沿用场景自适应的 MODE_WEIGHTS，不改变默认评分行为。

权重以「百分比整数」存储（前端弹框直观），消费方按各组求和归一化为系数使用。
"""

from __future__ import annotations

import json
import threading
from pathlib import Path

# 三大维度的相对权重（专项层不在本弹框内，沿用场景自适应）
DEFAULT_RULES: dict[str, dict[str, float]] = {
    "general": {"technical": 35, "composition": 30, "aesthetic": 20},
    "technical": {
        "sharpness": 30,
        "exposure": 25,
        "color": 15,
        "white_balance": 10,
        "noise": 10,
        "dynamic_range": 10,
    },
    "composition": {"subject": 30, "balance": 20, "guide": 20, "space": 15, "layers": 15},
    "aesthetic": {"color_aesthetic": 28, "light": 24, "mood": 18, "style": 15, "creativity": 15},
}

# 子类型中文标签（前端弹框直接渲染，避免在渲染层再维护一份）
LABELS: dict[str, dict[str, str]] = {
    "general": {"technical": "技术质量", "composition": "构图质量", "aesthetic": "审美质量"},
    "technical": {
        "sharpness": "清晰度",
        "exposure": "曝光",
        "color": "色彩还原",
        "white_balance": "白平衡",
        "noise": "噪点控制",
        "dynamic_range": "动态范围",
    },
    "composition": {
        "subject": "主体突出",
        "balance": "视觉平衡",
        "guide": "引导线 / 三分",
        "space": "空间留白",
        "layers": "层次感",
    },
    "aesthetic": {
        "color_aesthetic": "色彩美学",
        "light": "光影",
        "mood": "情绪氛围",
        "style": "风格统一",
        "creativity": "创意表达",
    },
}

_lock = threading.Lock()
_path: Path | None = None
_rules: dict[str, dict[str, float]] = {k: dict(v) for k, v in DEFAULT_RULES.items()}
_customized = False


def init(data_dir) -> None:
    """引擎启动时调用，绑定持久化文件并加载已保存规则。"""
    global _path
    _path = Path(data_dir) / "scoring_rules.json"
    load()


def _merge(raw: dict) -> dict[str, dict[str, float]]:
    """以默认结构为骨架，仅吸收合法键，缺失项回落默认值。"""
    out: dict[str, dict[str, float]] = {}
    for grp, defs in DEFAULT_RULES.items():
        rg = (raw.get(grp) if isinstance(raw, dict) else None) or {}
        out[grp] = {k: float(rg.get(k, dv)) for k, dv in defs.items()}
    return out


def load() -> None:
    global _rules, _customized
    if _path and _path.exists():
        try:
            _rules = _merge(json.loads(_path.read_text("utf-8")))
            _customized = True
            return
        except Exception:
            pass
    _rules = {k: dict(v) for k, v in DEFAULT_RULES.items()}
    _customized = False


def save(new_rules: dict) -> dict[str, dict[str, float]]:
    global _rules, _customized
    merged = _merge(new_rules or {})
    with _lock:
        _rules = merged
        _customized = True
        if _path:
            _path.write_text(json.dumps(merged, ensure_ascii=False, indent=2), "utf-8")
    return merged


def get_rules() -> dict[str, dict[str, float]]:
    with _lock:
        return {k: dict(v) for k, v in _rules.items()}


def customized() -> bool:
    return _customized


def defaults() -> dict[str, dict[str, float]]:
    return {k: dict(v) for k, v in DEFAULT_RULES.items()}


def labels() -> dict[str, dict[str, str]]:
    return {k: dict(v) for k, v in LABELS.items()}


def _norm(group: str) -> dict[str, float]:
    w = _rules.get(group, DEFAULT_RULES[group])
    s = sum(w.values()) or 1.0
    return {k: v / s for k, v in w.items()}


def tech_weights() -> dict[str, float]:
    return _norm("technical")


def comp_weights() -> dict[str, float]:
    return _norm("composition")


def aes_weights() -> dict[str, float]:
    return _norm("aesthetic")


def general_weights() -> dict[str, float]:
    return _norm("general")
