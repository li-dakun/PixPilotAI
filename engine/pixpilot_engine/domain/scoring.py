"""AI 评分引擎 V2.0（纯算法实现，numpy + PIL，本地运行，无模型依赖）。

按《评分标准 V2.0》搭建多层架构：
  通用层：技术质量(Technical) / 构图质量(Composition) / 审美质量(Aesthetic)
  专项层：人像 / 风景 / 街拍 / 婚礼 / 儿童 / 建筑 / 产品 / 美食 / 体育 —— 按场景自适应启用
AI 先识别场景（category），再选对应权重模板加权综合分，给出等级与标签。

可算维度用经典图像算法实现；需深度模型的维度（人脸表情/眼神等）预留 pending 槽位。
后续接 ONNX 模型时，仅替换对应 _xxx 函数即可，数据库与前端结构不变。
"""

from __future__ import annotations

import numpy as np
from PIL import Image, ImageFilter

from . import scoring_config

WORK = 512  # 评分工作尺寸（长边），平衡精度与速度

# 场景 → 评分模式（与需求文档 V6.0 的智能分类对齐）
CATEGORY_MODE = {
    "人像摄影": "portrait",
    "风景摄影": "landscape",
    "花卉摄影": "flower",
    "街拍摄影": "street",
    "婚礼摄影": "wedding",
    "儿童摄影": "children",
    "宠物摄影": "pet",
    "建筑摄影": "architecture",
    "产品摄影": "product",
    "美食摄影": "food",
    "体育摄影": "sports",
}
MODE_LABEL = {
    "portrait": "人像模式",
    "landscape": "风景模式",
    "flower": "花卉模式",
    "street": "街拍模式",
    "wedding": "婚礼模式",
    "children": "儿童模式",
    "pet": "宠物模式",
    "architecture": "建筑模式",
    "product": "产品模式",
    "food": "美食模式",
    "sports": "体育模式",
}
# 场景自适应权重（通用三层 + 专项层），对应需求文档各摄影门类评分目标
MODE_WEIGHTS = {
    "portrait": {"technical": 0.10, "composition": 0.20, "aesthetic": 0.35, "specialized": 0.35},
    "landscape": {"technical": 0.15, "composition": 0.30, "aesthetic": 0.30, "specialized": 0.25},
    "flower": {"technical": 0.12, "composition": 0.23, "aesthetic": 0.40, "specialized": 0.25},
    "street": {"technical": 0.10, "composition": 0.20, "aesthetic": 0.35, "specialized": 0.35},
    "wedding": {"technical": 0.10, "composition": 0.15, "aesthetic": 0.30, "specialized": 0.45},
    "children": {"technical": 0.15, "composition": 0.20, "aesthetic": 0.35, "specialized": 0.30},
    "pet": {"technical": 0.15, "composition": 0.20, "aesthetic": 0.30, "specialized": 0.35},
    "architecture": {"technical": 0.10, "composition": 0.35, "aesthetic": 0.25, "specialized": 0.30},
    "product": {"technical": 0.30, "composition": 0.15, "aesthetic": 0.30, "specialized": 0.25},
    "food": {"technical": 0.10, "composition": 0.20, "aesthetic": 0.45, "specialized": 0.25},
    "sports": {"technical": 0.15, "composition": 0.15, "aesthetic": 0.35, "specialized": 0.35},
}
SPECIALIZED_LABEL = {
    "portrait": "人像表现",
    "landscape": "风景表现",
    "flower": "花卉表现",
    "street": "街拍叙事",
    "wedding": "婚礼情绪",
    "children": "儿童表现",
    "pet": "宠物表现",
    "architecture": "建筑线条",
    "product": "产品商业表达",
    "food": "美食食欲表达",
    "sports": "体育瞬间",
}

# 深度软维度（情绪 / 叙事 / 决定性瞬间）按门类的相对权重，开启深度模型后并入综合分。
# 人像/儿童重情绪，街拍/婚礼重叙事，体育重瞬间；静物类整体占比低。三者和为 1。
MODE_SOFT_WEIGHTS = {
    "portrait": {"emotion": 0.60, "narrative": 0.20, "moment": 0.20},
    "children": {"emotion": 0.55, "narrative": 0.10, "moment": 0.35},
    "wedding": {"emotion": 0.40, "narrative": 0.35, "moment": 0.25},
    "street": {"emotion": 0.15, "narrative": 0.45, "moment": 0.40},
    "sports": {"emotion": 0.15, "narrative": 0.25, "moment": 0.60},
    "pet": {"emotion": 0.45, "narrative": 0.20, "moment": 0.35},
    "landscape": {"emotion": 0.20, "narrative": 0.60, "moment": 0.20},
    "flower": {"emotion": 0.30, "narrative": 0.55, "moment": 0.15},
    "architecture": {"emotion": 0.15, "narrative": 0.65, "moment": 0.20},
    "product": {"emotion": 0.20, "narrative": 0.60, "moment": 0.20},
    "food": {"emotion": 0.30, "narrative": 0.55, "moment": 0.15},
}
# 软维度并入综合分的占比（其余为技术/构图/审美/专项的主干分）。
SOFT_BLEND = 0.12

# 技术/构图/审美的子类型默认权重（与 scoring_config.DEFAULT_RULES 一致）。
# 实际评分读取 scoring_config（用户可在「设置 → 评分规则」动态调整）；以下常量保留为文档化默认值。
TECH_W = {
    "sharpness": 0.30,
    "exposure": 0.25,
    "color": 0.15,
    "white_balance": 0.10,
    "noise": 0.10,
    "dynamic_range": 0.10,
}
# 构图质量内部权重
COMP_W = {"subject": 0.30, "balance": 0.20, "guide": 0.20, "space": 0.15, "layers": 0.15}
# 审美质量内部权重
AES_W = {"color_aesthetic": 0.28, "light": 0.24, "mood": 0.18, "style": 0.15, "creativity": 0.15}


def _clip(v: float) -> float:
    return float(max(0.0, min(100.0, v)))


# ---------------- 技术质量 ----------------
def _sharpness(gray: np.ndarray) -> float:
    lap = -4 * gray[1:-1, 1:-1] + gray[:-2, 1:-1] + gray[2:, 1:-1] + gray[1:-1, :-2] + gray[1:-1, 2:]
    return _clip(np.sqrt(lap.var()) * 6.0)


def _exposure(gray: np.ndarray) -> float:
    detail = _exposure_detail(gray)
    shadow = detail["shadow"]
    highlight = detail["highlight"]
    penalty = (max(0.0, shadow - 0.05) + max(0.0, highlight - 0.05)) * 180.0
    return _clip(100.0 - penalty)


def _exposure_detail(gray: np.ndarray) -> dict:
    g = gray.ravel()
    total = g.size or 1
    return {
        "mean": float(g.mean() / 255.0),
        "shadow": float(np.count_nonzero(g < 18) / total),
        "deep_shadow": float(np.count_nonzero(g < 8) / total),
        "highlight": float(np.count_nonzero(g > 238) / total),
        "clipped_highlight": float(np.count_nonzero(g > 248) / total),
    }


def _color_accuracy(hsv: np.ndarray) -> float:
    """饱和度合理度：过饱和（艳俗）与欠饱和（发灰）都扣分。"""
    sat = hsv[:, :, 1].mean() / 255.0
    # 理想饱和度区间约 0.25~0.55，偏离扣分
    if sat < 0.25:
        score = 100.0 - (0.25 - sat) * 260.0
    elif sat > 0.55:
        score = 100.0 - (sat - 0.55) * 200.0
    else:
        score = 100.0
    return _clip(score)


def _white_balance(rgb: np.ndarray) -> float:
    """灰世界假设：R/G/B 通道均值越接近，白平衡越中性。"""
    means = rgb.reshape(-1, 3).mean(axis=0) + 1e-6
    ratio = means / means.mean()
    dev = float(np.abs(ratio - 1.0).mean())  # 平均偏差
    return _clip(100.0 - dev * 230.0)


def _noise(gray: np.ndarray) -> float:
    """高频噪声估计：原图与 3x3 中值的差，在平滑区域应很小。"""
    pil = Image.fromarray(gray.astype(np.uint8))
    med = np.asarray(pil.filter(ImageFilter.MedianFilter(3)), dtype=np.float32)
    resid = np.abs(gray - med)
    # 取较平滑区域（残差较小的一半）的噪声水平
    flat = resid[resid < np.percentile(resid, 60)]
    level = float(flat.mean()) if flat.size else float(resid.mean())
    return _clip(100.0 - level * 14.0)


def _dynamic_range(gray: np.ndarray) -> float:
    """有效动态范围：1%~99% 分位的亮度跨度。"""
    lo, hi = np.percentile(gray, [1, 99])
    span = (hi - lo) / 255.0
    return _clip(span * 118.0)


# ---------------- 构图质量 ----------------
def _saliency(gray: np.ndarray) -> np.ndarray:
    """简易显著性：边缘强度图（梯度幅值），归一化到 0..1。"""
    gy, gx = np.gradient(gray)
    mag = np.hypot(gx, gy)
    m = mag.max()
    return mag / m if m > 1e-6 else mag


def _subject(sal: np.ndarray) -> float:
    """主体突出度：中心区域显著性占比，理想主体占画面 25%~60%。"""
    h, w = sal.shape
    cy0, cy1 = int(h * 0.2), int(h * 0.8)
    cx0, cx1 = int(w * 0.2), int(w * 0.8)
    center = sal[cy0:cy1, cx0:cx1].sum()
    total = sal.sum() + 1e-6
    ratio = center / total  # 中心显著占比
    # 显著主体集中在中央区域得分高
    return _clip(40.0 + ratio * 80.0)


def _balance(sal: np.ndarray) -> float:
    """视觉平衡：左右、上下显著重量的均衡度。"""
    h, w = sal.shape
    left, right = sal[:, : w // 2].sum(), sal[:, w // 2 :].sum()
    top, bottom = sal[: h // 2, :].sum(), sal[h // 2 :, :].sum()
    lr = abs(left - right) / (left + right + 1e-6)
    tb = abs(top - bottom) / (top + bottom + 1e-6)
    return _clip(100.0 - (lr * 0.6 + tb * 0.4) * 130.0)


def _guide(sal: np.ndarray) -> float:
    """引导关系：显著重心是否落在三分线交点附近（三分法/黄金分割）。"""
    h, w = sal.shape
    ys, xs = np.indices(sal.shape)
    s = sal.sum() + 1e-6
    cy = (ys * sal).sum() / s / h
    cx = (xs * sal).sum() / s / w
    thirds = [1 / 3, 2 / 3]
    dx = min(abs(cx - t) for t in thirds)
    dy = min(abs(cy - t) for t in thirds)
    dist = np.hypot(dx, dy)  # 到最近三分交点的距离
    return _clip(100.0 - dist * 200.0)


def _space(sal: np.ndarray) -> float:
    """空间利用：主体不贴边、四周有合理留白。"""
    h, w = sal.shape
    b = max(2, int(min(h, w) * 0.06))
    border = sal[:b, :].sum() + sal[-b:, :].sum() + sal[:, :b].sum() + sal[:, -b:].sum()
    edge_ratio = border / (sal.sum() + 1e-6)  # 显著性贴边比例
    return _clip(100.0 - edge_ratio * 160.0)


def _layers(gray: np.ndarray) -> float:
    """层次感：上/中/下三带的锐度差异，反映前中后景分层。"""
    h = gray.shape[0]
    bands = [gray[: h // 3], gray[h // 3 : 2 * h // 3], gray[2 * h // 3 :]]
    sharp = [np.hypot(*np.gradient(b)).mean() for b in bands]
    spread = float(np.std(sharp) / (np.mean(sharp) + 1e-6))
    return _clip(45.0 + spread * 130.0)


# ---------------- 审美质量 ----------------
def _color_aesthetic(hsv: np.ndarray) -> float:
    """色彩美学：主色相集中度（和谐）+ 适度色彩层次。"""
    hue = hsv[:, :, 0].ravel()
    sat = hsv[:, :, 1].ravel()
    mask = sat > 40  # 只统计有彩色像素
    if mask.sum() < 50:
        return 62.0  # 近无彩色，给中性分
    hist, _ = np.histogram(hue[mask], bins=12, range=(0, 256))
    hist = hist / hist.sum()
    # 和谐：分布集中（主色调明确）但不单调
    top2 = np.sort(hist)[-2:].sum()
    entropy = -np.sum(hist[hist > 0] * np.log(hist[hist > 0])) / np.log(12)
    score = 55.0 + top2 * 35.0 + (1 - abs(entropy - 0.6)) * 18.0
    return _clip(score)


def _light(gray: np.ndarray) -> float:
    """光影美学：明暗分离度（光比），适度高对比更有光影层次。"""
    lo, hi = np.percentile(gray, [10, 90])
    contrast = (hi - lo) / 255.0
    std = gray.std() / 90.0
    return _clip(40.0 + contrast * 60.0 + min(std, 1.0) * 25.0)


def _mood(rgb: np.ndarray, gray: np.ndarray) -> tuple[float, str]:
    """情绪氛围：由色温与明度启发式给分并产出标签。"""
    means = rgb.reshape(-1, 3).mean(axis=0)
    warmth = (means[0] - means[2]) / 255.0  # R-B，正暖负冷
    bright = gray.mean() / 255.0
    if warmth > 0.06:
        tag = "暖调" if bright > 0.45 else "温暖"
    elif warmth < -0.06:
        tag = "冷峻" if bright < 0.5 else "清冷"
    else:
        tag = "中性"
    # 有明确情绪倾向 + 适中明度得分高
    score = 60.0 + abs(warmth) * 120.0 + (1 - abs(bright - 0.5)) * 24.0
    return _clip(score), tag


def _style_unity(hsv: np.ndarray, gray: np.ndarray) -> float:
    """风格统一：色相集中、曝光分布稳定、局部对比不割裂。"""
    hue = hsv[:, :, 0].ravel()
    sat = hsv[:, :, 1].ravel()
    mask = sat > 35
    if mask.sum() < 50:
        hue_unity = 74.0
    else:
        hist, _ = np.histogram(hue[mask], bins=18, range=(0, 256))
        hist = hist / (hist.sum() + 1e-6)
        hue_unity = 45.0 + np.sort(hist)[-3:].sum() * 70.0
    h, w = gray.shape
    tiles = []
    for y in range(0, h, max(1, h // 4)):
        for x in range(0, w, max(1, w // 4)):
            tile = gray[y : min(h, y + h // 4), x : min(w, x + w // 4)]
            if tile.size:
                tiles.append(float(tile.mean()))
    exposure_unity = 100.0 - min(55.0, float(np.std(tiles)) * 0.9) if tiles else 70.0
    return _clip(hue_unity * 0.58 + exposure_unity * 0.42)


def _creativity(hsv: np.ndarray, gray: np.ndarray, sal: np.ndarray) -> float:
    """创意表达：非常规构图、色彩层次和光影反差的综合启发式。"""
    h, w = sal.shape
    ys, xs = np.indices(sal.shape)
    s = sal.sum() + 1e-6
    cy = (ys * sal).sum() / s / h
    cx = (xs * sal).sum() / s / w
    center_dist = float(np.hypot(cx - 0.5, cy - 0.5))
    off_center = min(center_dist / 0.38, 1.0) * 26.0
    hue = hsv[:, :, 0].ravel()
    sat = hsv[:, :, 1].ravel()
    mask = sat > 45
    if mask.sum() < 50:
        color_variety = 8.0
    else:
        hist, _ = np.histogram(hue[mask], bins=12, range=(0, 256))
        hist = hist / (hist.sum() + 1e-6)
        entropy = -np.sum(hist[hist > 0] * np.log(hist[hist > 0])) / np.log(12)
        color_variety = float(entropy) * 26.0
    contrast = (np.percentile(gray, 92) - np.percentile(gray, 8)) / 255.0 * 28.0
    layer = min(float(np.std(np.hypot(*np.gradient(gray))) / 8.0), 1.0) * 18.0
    return _clip(32.0 + off_center + color_variety + contrast + layer)


# ---------------- 等级与标签 ----------------
CLIP_LABEL = "CLIP ViT-B/32"


def reblend_from_config(detail: dict, deep_on: bool) -> float:
    """按当前「评分规则」从已存子项分即时重算 technical/composition/aesthetic/total/grade。

    供「设置 → 评分规则」保存后即时重算使用：直接复用库中已存的各子类型分（清晰度、
    曝光、主体、光影…），按新子类型权重重算三大维度分，再按新三大维度相对权重合成综合分，
    无需重新读图，因此对整库照片秒级生效。深度模型开启且已有专项层分时纳入专项层并用严格分档。
    返回新综合分（同时已就地修改 detail）。
    """
    tw, cw, aw = scoring_config.tech_weights(), scoring_config.comp_weights(), scoring_config.aes_weights()
    gw = scoring_config.general_weights()
    tech = detail.get("technical") or {}
    comp = detail.get("composition") or {}
    aes = detail.get("aesthetic") or {}
    t = round(sum(float(tech.get(k, 0.0)) * w for k, w in tw.items()), 1)
    c = round(sum(float(comp.get(k, 0.0)) * w for k, w in cw.items()), 1)
    a = round(sum(float(aes.get(k, 0.0)) * w for k, w in aw.items()), 1)
    tech["score"], comp["score"], aes["score"] = t, c, a
    detail["technical"], detail["composition"], detail["aesthetic"] = tech, comp, aes

    spec = detail.get("specialized") or {}
    s = float(spec.get("score") or 0.0)
    prev_w = detail.get("weights") or {}
    spec_share = float(prev_w.get("specialized") or 0.0) if (deep_on and s > 0) else 0.0
    gen_scale = 1.0 - spec_share
    wt, wc, wa = gw["technical"] * gen_scale, gw["composition"] * gen_scale, gw["aesthetic"] * gen_scale
    denom = wt + wc + wa + spec_share or 1.0
    base = (t * wt + c * wc + a * wa + s * spec_share) / denom
    penalty = float(detail.get("problem_penalty") or 0.0)
    total = round(_clip(base - penalty), 1)

    detail["total"] = total
    detail["grade"] = grade_of_strict(total) if (deep_on and s > 0) else grade_of(total)
    detail["weights"] = {
        "technical": round(wt, 4),
        "composition": round(wc, 4),
        "aesthetic": round(wa, 4),
        "specialized": round(spec_share, 4),
    }
    detail["custom_weight"] = scoring_config.customized()
    if isinstance(detail.get("pipeline"), dict):
        detail["pipeline"]["composition_score"] = c
        detail["pipeline"]["aesthetic_score"] = a
        detail["pipeline"]["total_score"] = total
        detail["pipeline"]["auto_pick"] = total >= 80
    return total


def grade_of(total: float) -> str:
    for thr, g in ((98, "SSS+"), (95, "SSS"), (90, "SS"), (85, "S"), (75, "A"), (60, "B")):
        if total >= thr:
            return g
    return "C"


def grade_of_strict(total: float) -> str:
    """深度模型专用的更严格分档（各档阈值显著高于纯算法：S 需 88、A 需 80、B 需 66）。"""
    for thr, g in ((99, "SSS+"), (96, "SSS"), (92, "SS"), (88, "S"), (80, "A"), (66, "B")):
        if total >= thr:
            return g
    return "C"


def _tags(tech: dict, comp: dict, aes: dict, mood_tag: str) -> list:
    tags = []
    if tech["sharpness"] >= 85:
        tags.append("清晰")
    elif tech["sharpness"] < 35:
        tags.append("跑焦")
    if tech["exposure"] < 45:
        tags.append("曝光异常")
    if comp["guide"] >= 75:
        tags.append("三分法")
    if comp["subject"] >= 80:
        tags.append("主体突出")
    if aes["light"] >= 80:
        tags.append("光影丰富")
    if mood_tag != "中性":
        tags.append(mood_tag)
    return tags


def _severity(score: float, mild: float = 85.0, medium: float = 70.0, severe: float = 40.0) -> str | None:
    if score < severe:
        return "严重"
    if score < medium:
        return "中度"
    if score < mild:
        return "轻度"
    return None


def _problem(
    typ: str,
    group: str,
    label: str,
    severity: str,
    score: float,
    penalty: float,
    hint: str,
) -> dict:
    return {
        "type": typ,
        "group": group,
        "label": label,
        "severity": severity,
        "score": round(float(score), 1),
        "penalty": round(float(penalty), 1),
        "hint": hint,
    }


def _detect_problems(
    technical: dict,
    composition: dict,
    aesthetic: dict,
    mode: str,
    category: str | None,
    gray: np.ndarray,
) -> list:
    """按 V6.0 需求输出可解释的问题照片标签。

    这里先用无模型启发式覆盖技术、构图、风景专项和色彩问题；人像闭眼/表情等
    依赖后续人脸模型接入，保持在 specialized pending 层，不做假判断。
    """
    problems: list[dict] = []
    exposure = _exposure_detail(gray)

    sev = _severity(technical["sharpness"])
    if sev:
        problems.append(
            _problem(
                "focus",
                "technical",
                "失焦 / 画面不清晰",
                sev,
                technical["sharpness"],
                {"轻度": 4, "中度": 9, "严重": 16}[sev],
                "边缘细节偏软，建议谨慎入选。",
            )
        )

    if technical["exposure"] < 85:
        if exposure["clipped_highlight"] > 0.08 or exposure["highlight"] > 0.18:
            sev = (
                "严重"
                if exposure["clipped_highlight"] > 0.18
                else "中度" if exposure["highlight"] > 0.28 else "轻度"
            )
            problems.append(
                _problem(
                    "overexposure",
                    "technical",
                    "高光过曝",
                    sev,
                    technical["exposure"],
                    {"轻度": 4, "中度": 8, "严重": 14}[sev],
                    "亮部细节有丢失风险。",
                )
            )
        elif exposure["deep_shadow"] > 0.10 or exposure["shadow"] > 0.24 or exposure["mean"] < 0.26:
            sev = (
                "严重"
                if exposure["mean"] < 0.18 or exposure["deep_shadow"] > 0.22
                else "中度" if exposure["shadow"] > 0.34 else "轻度"
            )
            problems.append(
                _problem(
                    "underexposure",
                    "technical",
                    "暗部欠曝",
                    sev,
                    technical["exposure"],
                    {"轻度": 4, "中度": 8, "严重": 14}[sev],
                    "暗部面积偏大，主体可能不够通透。",
                )
            )

    sev = _severity(technical["noise"], mild=78, medium=58, severe=35)
    if sev:
        problems.append(
            _problem(
                "noise",
                "technical",
                "高噪点",
                sev,
                technical["noise"],
                {"轻度": 3, "中度": 6, "严重": 10}[sev],
                "平滑区域纹理偏脏。",
            )
        )

    sev = _severity(technical["white_balance"], mild=80, medium=62, severe=42)
    if sev:
        problems.append(
            _problem(
                "white_balance",
                "color",
                "白平衡偏色",
                sev,
                technical["white_balance"],
                {"轻度": 3, "中度": 6, "严重": 9}[sev],
                "RGB 通道偏差较大。",
            )
        )

    sev = _severity(technical["color"], mild=76, medium=58, severe=38)
    if sev:
        problems.append(
            _problem(
                "color",
                "color",
                "色彩异常",
                sev,
                technical["color"],
                {"轻度": 2, "中度": 5, "严重": 8}[sev],
                "饱和度可能过低或过高。",
            )
        )

    aesthetic_checks = [
        ("aesthetic_color", "色彩美感不足", aesthetic["color_aesthetic"], "色彩关系不够协调或层次不足。"),
        ("aesthetic_light", "光影表现弱", aesthetic["light"], "明暗层次和光线塑造不够突出。"),
        ("aesthetic_mood", "情绪氛围弱", aesthetic["mood"], "画面色温和明度没有形成明确氛围。"),
        ("style_unity", "风格统一度不足", aesthetic["style"], "色相、曝光或局部对比略显割裂。"),
        ("creativity", "创意表达不足", aesthetic["creativity"], "构图变化、色彩层次或视觉张力偏保守。"),
    ]
    for typ, label, score, hint in aesthetic_checks:
        sev = _severity(score, mild=68, medium=52, severe=35)
        if sev:
            problems.append(
                _problem(typ, "aesthetic", label, sev, score, {"轻度": 2, "中度": 5, "严重": 8}[sev], hint)
            )

    comp_checks = [
        ("subject_small", "主体不突出 / 可能过小", composition["subject"], "主体占比或中心显著性不足。"),
        ("imbalance", "画面失衡", composition["balance"], "左右或上下视觉重量差异较大。"),
        ("composition", "构图关系弱", composition["guide"], "主体显著重心远离三分线关系。"),
        ("edge_crop", "主体贴边 / 边缘切割", composition["space"], "边缘显著性偏高，可能存在压边或裁切。"),
    ]
    for typ, label, score, hint in comp_checks:
        sev = _severity(score, mild=72, medium=55, severe=35)
        if sev:
            problems.append(
                _problem(typ, "composition", label, sev, score, {"轻度": 3, "中度": 6, "严重": 10}[sev], hint)
            )

    if mode == "landscape":
        if composition["layers"] < 58:
            sev = "严重" if composition["layers"] < 35 else "中度" if composition["layers"] < 48 else "轻度"
            problems.append(
                _problem(
                    "missing_foreground",
                    "landscape",
                    "前景 / 层次不足",
                    sev,
                    composition["layers"],
                    {"轻度": 3, "中度": 6, "严重": 9}[sev],
                    "风景画面缺少明显前中后景分层。",
                )
            )
        if exposure["clipped_highlight"] > 0.10:
            problems.append(
                _problem(
                    "blown_sky",
                    "landscape",
                    "天空高光死白",
                    "中度",
                    technical["exposure"],
                    7,
                    "风景照片天空区域可能丢失细节。",
                )
            )
    elif mode == "portrait":
        portrait_score = (
            composition["subject"] * 0.35
            + aesthetic["mood"] * 0.25
            + aesthetic["light"] * 0.20
            + technical["sharpness"] * 0.20
        )
        if portrait_score < 64:
            sev = "严重" if portrait_score < 42 else "中度" if portrait_score < 54 else "轻度"
            problems.append(
                _problem(
                    "portrait_expression",
                    "portrait",
                    "人像主体表现不足",
                    sev,
                    portrait_score,
                    {"轻度": 3, "中度": 7, "严重": 12}[sev],
                    "人像照片需要主体清晰、表情氛围和光线共同成立。",
                )
            )
    elif mode == "street":
        story_score = (
            composition["guide"] * 0.30
            + composition["balance"] * 0.20
            + aesthetic["creativity"] * 0.30
            + aesthetic["mood"] * 0.20
        )
        if story_score < 62:
            sev = "严重" if story_score < 40 else "中度" if story_score < 52 else "轻度"
            problems.append(
                _problem(
                    "street_story",
                    "street",
                    "街拍叙事不足",
                    sev,
                    story_score,
                    {"轻度": 3, "中度": 7, "严重": 11}[sev],
                    "街拍需要瞬间价值、环境关系和叙事张力。",
                )
            )
    elif mode == "wedding":
        wedding_score = (
            aesthetic["mood"] * 0.35
            + aesthetic["light"] * 0.25
            + composition["subject"] * 0.25
            + technical["exposure"] * 0.15
        )
        if wedding_score < 65:
            sev = "严重" if wedding_score < 42 else "中度" if wedding_score < 54 else "轻度"
            problems.append(
                _problem(
                    "wedding_emotion",
                    "wedding",
                    "婚礼情绪价值不足",
                    sev,
                    wedding_score,
                    {"轻度": 3, "中度": 7, "严重": 12}[sev],
                    "婚礼照片应优先保留情绪、关系和故事价值。",
                )
            )
    elif mode == "children":
        child_score = (
            technical["sharpness"] * 0.25
            + aesthetic["mood"] * 0.30
            + aesthetic["color_aesthetic"] * 0.20
            + composition["subject"] * 0.25
        )
        if child_score < 64:
            sev = "严重" if child_score < 42 else "中度" if child_score < 54 else "轻度"
            problems.append(
                _problem(
                    "children_moment",
                    "children",
                    "儿童表现不足",
                    sev,
                    child_score,
                    {"轻度": 3, "中度": 7, "严重": 12}[sev],
                    "儿童摄影需要表情、互动、色彩和清晰瞬间同时达标。",
                )
            )
    elif mode == "architecture":
        arch_score = (
            composition["balance"] * 0.30
            + composition["guide"] * 0.30
            + technical["sharpness"] * 0.20
            + aesthetic["light"] * 0.20
        )
        if arch_score < 64:
            sev = "严重" if arch_score < 42 else "中度" if arch_score < 54 else "轻度"
            problems.append(
                _problem(
                    "architecture_lines",
                    "architecture",
                    "建筑线条 / 透视表现弱",
                    sev,
                    arch_score,
                    {"轻度": 3, "中度": 7, "严重": 12}[sev],
                    "建筑摄影需要线条、透视、构图秩序和清晰度。",
                )
            )
    elif mode == "product":
        product_score = (
            technical["sharpness"] * 0.35
            + technical["exposure"] * 0.20
            + composition["subject"] * 0.25
            + aesthetic["style"] * 0.20
        )
        if product_score < 68:
            sev = "严重" if product_score < 45 else "中度" if product_score < 58 else "轻度"
            problems.append(
                _problem(
                    "product_clarity",
                    "product",
                    "产品商业表达不足",
                    sev,
                    product_score,
                    {"轻度": 3, "中度": 7, "严重": 12}[sev],
                    "产品图需要主体清晰、光线干净、风格稳定。",
                )
            )
    elif mode == "food":
        food_score = (
            aesthetic["color_aesthetic"] * 0.30
            + aesthetic["light"] * 0.25
            + aesthetic["mood"] * 0.20
            + composition["subject"] * 0.25
        )
        if food_score < 66:
            sev = "严重" if food_score < 43 else "中度" if food_score < 55 else "轻度"
            problems.append(
                _problem(
                    "food_appetite",
                    "food",
                    "美食食欲表达不足",
                    sev,
                    food_score,
                    {"轻度": 3, "中度": 7, "严重": 12}[sev],
                    "美食摄影需要色彩、光线和主体质感拉起食欲。",
                )
            )
    elif mode == "sports":
        sports_score = (
            technical["sharpness"] * 0.30
            + composition["subject"] * 0.25
            + aesthetic["creativity"] * 0.25
            + composition["space"] * 0.20
        )
        if sports_score < 64:
            sev = "严重" if sports_score < 42 else "中度" if sports_score < 54 else "轻度"
            problems.append(
                _problem(
                    "sports_moment",
                    "sports",
                    "体育决定性瞬间不足",
                    sev,
                    sports_score,
                    {"轻度": 3, "中度": 7, "严重": 12}[sev],
                    "体育照片需要清晰动作、主体突出和运动张力。",
                )
            )

    # 同类问题只保留扣分最高的一条，避免一个坏维度刷屏。
    by_type: dict[str, dict] = {}
    for p in problems:
        old = by_type.get(p["type"])
        if old is None or p["penalty"] > old["penalty"]:
            by_type[p["type"]] = p
    return sorted(by_type.values(), key=lambda p: p["penalty"], reverse=True)


def _narrative_score(mode: str, composition: dict, aesthetic: dict, technical: dict) -> float:
    if mode in ("street", "wedding", "sports"):
        return _clip(
            composition["guide"] * 0.25
            + composition["balance"] * 0.15
            + aesthetic["mood"] * 0.25
            + aesthetic["creativity"] * 0.25
            + technical["sharpness"] * 0.10
        )
    if mode in ("portrait", "children"):
        return _clip(
            composition["subject"] * 0.30
            + aesthetic["mood"] * 0.35
            + aesthetic["light"] * 0.20
            + aesthetic["creativity"] * 0.15
        )
    return _clip(
        composition["layers"] * 0.25
        + composition["guide"] * 0.25
        + aesthetic["mood"] * 0.25
        + aesthetic["style"] * 0.25
    )


# ---------------- 主入口 ----------------
def score_arrays(img: Image.Image):
    """评分用的工作数组：(rgb, gray, hsv)。长边压到 WORK，平衡精度与速度。"""
    im = img.convert("RGB")
    if max(im.size) > WORK:
        im = im.copy()
        im.thumbnail((WORK, WORK))
    rgb = np.asarray(im, dtype=np.float32)
    gray = rgb @ np.array([0.299, 0.587, 0.114], dtype=np.float32)
    hsv = np.asarray(im.convert("HSV"), dtype=np.float32)
    return rgb, gray, hsv


def compute_technical(rgb: np.ndarray, gray: np.ndarray, hsv: np.ndarray) -> dict:
    """技术质量多指标算法（清晰/曝光/色彩/白平衡/噪点/动态范围）→ 含 score 的 dict。"""
    technical = {
        "sharpness": round(_sharpness(gray), 1),
        "exposure": round(_exposure(gray), 1),
        "color": round(_color_accuracy(hsv), 1),
        "white_balance": round(_white_balance(rgb), 1),
        "noise": round(_noise(gray), 1),
        "dynamic_range": round(_dynamic_range(gray), 1),
    }
    technical["score"] = round(sum(technical[k] * w for k, w in scoring_config.tech_weights().items()), 1)
    return technical


def compute_composition(gray: np.ndarray):
    """构图显著性多指标算法（主体/平衡/引导线/留白/层次）→ (含 score 的 dict, saliency 图)。"""
    sal = _saliency(gray)
    composition = {
        "subject": round(_subject(sal), 1),
        "balance": round(_balance(sal), 1),
        "guide": round(_guide(sal), 1),
        "space": round(_space(sal), 1),
        "layers": round(_layers(gray), 1),
    }
    composition["score"] = round(sum(composition[k] * w for k, w in scoring_config.comp_weights().items()), 1)
    return composition, sal


def technical_for_image(img: Image.Image) -> dict:
    """独立入口：给定 PIL 图直接算技术分（供模型适配器在无上下文时调用）。"""
    rgb, gray, hsv = score_arrays(img)
    return compute_technical(rgb, gray, hsv)


def composition_for_image(img: Image.Image) -> dict:
    """独立入口：给定 PIL 图直接算构图分（供模型适配器在无上下文时调用）。"""
    _, gray, _ = score_arrays(img)
    return compute_composition(gray)[0]


def compute_scores(
    img: Image.Image, exif_info: dict, category: str | None, registry=None, embedding=None
) -> dict:
    rgb, gray, hsv = score_arrays(img)

    technical = compute_technical(rgb, gray, hsv)
    composition, sal = compute_composition(gray)

    mood_score, mood_tag = _mood(rgb, gray)
    aesthetic = {
        "color_aesthetic": round(_color_aesthetic(hsv), 1),
        "light": round(_light(gray), 1),
        "mood": round(mood_score, 1),
        "style": round(_style_unity(hsv, gray), 1),
        "creativity": round(_creativity(hsv, gray, sal), 1),
    }
    aesthetic["score"] = round(sum(aesthetic[k] * w for k, w in scoring_config.aes_weights().items()), 1)

    mode = CATEGORY_MODE.get(category or "", "street")
    w = dict(MODE_WEIGHTS[mode])
    # 用户自定义三大维度相对权重时，覆盖场景默认的通用三层（专项层占比保留，维持场景自适应）。
    if scoring_config.customized():
        g = scoring_config.general_weights()
        gen_scale = 1.0 - w["specialized"]
        w["technical"] = round(g["technical"] * gen_scale, 4)
        w["composition"] = round(g["composition"] * gen_scale, 4)
        w["aesthetic"] = round(g["aesthetic"] * gen_scale, 4)
    spec_label = SPECIALIZED_LABEL.get(mode)
    specialized = (
        {
            "label": spec_label,
            "score": None,  # 待接入：专项层需深度模型（人脸/场景/动作/商品）
            "pending": True,
        }
        if spec_label
        else {"label": None, "score": None, "pending": False}
    )

    # 综合分：专项层待接入，故按通用三层权重归一化加权
    gen_w = {"technical": w["technical"], "composition": w["composition"], "aesthetic": w["aesthetic"]}
    wsum = sum(gen_w.values()) or 1.0
    total = (
        technical["score"] * gen_w["technical"]
        + composition["score"] * gen_w["composition"]
        + aesthetic["score"] * gen_w["aesthetic"]
    ) / wsum
    problems = _detect_problems(technical, composition, aesthetic, mode, category, gray)
    penalty = min(35.0, sum(float(p["penalty"]) for p in problems))
    total = round(_clip(total - penalty), 1)

    deep_enabled = registry is not None and getattr(registry, "deep_enabled", False)
    result = {
        "total": total,
        "grade": grade_of(total),
        "mode": MODE_LABEL[mode],
        "engine": "纯算法",
        "technical": technical,
        "composition": composition,
        "aesthetic": aesthetic,
        "specialized": specialized,
        "weights": w,
        "tags": _tags(technical, composition, aesthetic, mood_tag),
        "problems": problems,
        "problem_count": len(problems),
        "problem_penalty": round(penalty, 1),
        "pipeline": {
            "scene_category": category,
            "composition_score": composition["score"],
            "aesthetic_score": aesthetic["score"],
            "emotion_score": aesthetic["mood"],
            "narrative_score": round(_narrative_score(mode, composition, aesthetic, technical), 1),
            "total_score": total,
            "auto_pick": total >= 80,
        },
        # 兼容旧字段（聚类代表选择、三档分类仍读 sharpness/exposure/total）
        "sharpness": technical["sharpness"],
        "exposure": technical["exposure"],
    }
    if deep_enabled:
        _apply_deep_models(result, img, category, registry, embedding, penalty)
    return result


def _apply_soft_dimensions(result: dict, clip, emb, mode: str, face_info) -> float | None:
    """情绪 / 叙事 / 决定性瞬间：CLIP 零样本真实评分（+ 人脸睁闭眼修正瞬间）。
    写入 result 与 pipeline，并返回按门类权重融合的软维度分；锚点缺失（旧 bank）返回 None。"""
    emo = clip.emotion(emb)
    narr = clip.narrative(emb)
    mom = clip.moment(emb)
    if emo is None or narr is None or mom is None:
        return None
    # 决定性瞬间：检出闭眼/眯眼明显削弱瞬间质量（峰值表情应睁眼）
    if face_info and face_info.get("any_closed"):
        mom *= 0.82
    emo, narr, mom = round(float(emo), 1), round(float(narr), 1), round(float(mom), 1)
    label = getattr(clip, "model_label", CLIP_LABEL)
    src = f"{label} 零样本"
    result["emotion"] = {"score": emo, "source": src}
    result["narrative"] = {"score": narr, "source": src}
    result["moment"] = {"score": mom, "source": src + ("（含人脸睁闭眼）" if face_info else "")}
    w = MODE_SOFT_WEIGHTS.get(mode, {"emotion": 0.34, "narrative": 0.33, "moment": 0.33})
    if isinstance(result.get("pipeline"), dict):
        result["pipeline"]["emotion_score"] = emo
        result["pipeline"]["narrative_score"] = narr
        result["pipeline"]["moment_score"] = mom
    return emo * w["emotion"] + narr * w["narrative"] + mom * w["moment"]


def _apply_deep_models(result: dict, img, category, registry, embedding, penalty: float) -> None:
    """开启深度模型后：用 CLIP 真实推理替换审美 / 专项维度，并按更严格的曲线与分档重算综合分。

    与纯算法的区别（真实、可验证）：
      · 审美分来自 CLIP 对「优秀作品 vs 劣质照片」的语义相似度，业余/随手拍打分更低；
      · 专项层来自 CLIP 对该门类好/坏锚点的零样本推理（不再是算法代理）；
      · 综合分经严格化曲线 + 更高分档阈值（精选更稀缺）。
    CLIP 权重缺失时诚实降级，不伪造「与纯算法不同」的结果。
    """
    clip = getattr(registry, "clip", None)
    emb = None
    if clip is not None and clip.available():
        emb = embedding if embedding is not None else clip.embed_image(img)
    if emb is None:
        result["engine"] = "深度模型（CLIP 权重缺失，回退纯算法）"
        models = registry.infer_models(img, {"technical": result["technical"], "composition": result["composition"]})
        result["deep_models"] = _deep_cards(registry, result, models, aes_source=None, obj_info=None)
        return

    mode = CATEGORY_MODE.get(category or "", "street")
    # 评分流水线实际调用 8 个深度推理适配器：先备好复用上下文（emb / 已算技术/构图分），
    # 审美与语义直接取适配器输出（审美适配器在放入 LAION 回归头时即用真实 MLP，否则 CLIP 零样本）。
    deep_ctx = {
        "emb": emb,
        "category": category,
        "mode": mode,
        "technical": result["technical"],
        "composition": result["composition"],
    }
    aes_out = registry.get("aesthetic").infer(img, deep_ctx)
    aes = aes_out["score"] if aes_out else round(float(clip.aesthetic(emb)), 1)
    sem_out = registry.get("semantic").infer(img, deep_ctx)
    scene_conf = sem_out["confidence"] if sem_out else clip.classify(None, emb)["confidence"]
    spec = clip.specialized(category, emb)
    spec = round(float(spec), 1) if spec is not None else None

    # 审美维度改用 CLIP 真实评估
    result["aesthetic"]["score"] = aes
    result["aesthetic"]["source"] = CLIP_LABEL

    spec_label = result["specialized"].get("label")
    if spec_label and spec is not None:
        result["specialized"].update(
            {
                "score": spec,
                "pending": False,
                "source": f"{CLIP_LABEL} 零样本",
                "conclusion": f"{spec_label}：CLIP 对该门类「优秀作品 vs 劣质照片」的语义相似度推理得出（{spec:.0f} 分）。",
            }
        )

    # 人脸分析（人物类场景）：真实人脸质量并入专项层 + 闭眼 / 主体过小问题（高优先级）
    face_info, face_problems = _apply_face(result, img, mode, spec, registry)
    # 目标检测（Pro 包）：主体识别 + 背景杂乱 + 非人物主体过小
    obj_info, obj_problems = _apply_objects(result, img, registry)
    extra_problems = list(face_problems) + list(obj_problems)
    # 把人脸结果回填上下文，供 moment 适配器修正瞬间分 + 人脸卡片复用（避免二次检测）
    deep_ctx["face_info"] = face_info
    deep_ctx["face_count"] = int((face_info or {}).get("face_count", 0))

    gw = result["weights"]
    spec_val = result["specialized"].get("score")
    if result["specialized"].get("label") and spec_val is not None:
        base = (
            result["technical"]["score"] * gw["technical"]
            + result["composition"]["score"] * gw["composition"]
            + aes * gw["aesthetic"]
            + float(spec_val) * gw["specialized"]
        )
    else:
        wsum = gw["technical"] + gw["composition"] + gw["aesthetic"] or 1.0
        base = (
            result["technical"]["score"] * gw["technical"]
            + result["composition"]["score"] * gw["composition"]
            + aes * gw["aesthetic"]
        ) / wsum

    # 合并人脸 / 目标问题并重算扣分（闭眼 penalty 高 → 排序靠前，符合问题优先级）
    if extra_problems:
        merged = {p["type"]: p for p in result.get("problems", [])}
        for p in extra_problems:
            merged[p["type"]] = p
        result["problems"] = sorted(merged.values(), key=lambda p: p["penalty"], reverse=True)
        result["problem_count"] = len(result["problems"])
    total_penalty = min(40.0, sum(float(p["penalty"]) for p in result.get("problems", [])))
    result["problem_penalty"] = round(total_penalty, 1)

    # 深度软维度：情绪 / 叙事 / 决定性瞬间（CLIP 零样本 + 人脸睁闭眼，可本地运行的真实信号），
    # 按门类权重并入综合分的 SOFT_BLEND 比例——使这三维真正参与评分，而非仅展示。
    soft = _apply_soft_dimensions(result, clip, emb, mode, face_info)

    # 综合分维持合理量纲，「严格」由 grade_of_strict 的高分档阈值体现（同分更难拿高等级），
    # 同时综合分本身已被 CLIP 真实审美/专项 + 人脸质量 + 软维度重排（与纯算法明显不同）。
    if soft is not None:
        base = (1.0 - SOFT_BLEND) * base + SOFT_BLEND * soft
    result["total"] = round(_clip(base - total_penalty), 1)
    result["grade"] = grade_of_strict(result["total"])
    has_face = bool(face_info and face_info.get("face_count", 0) > 0)
    has_obj = bool(obj_info and obj_info.get("count", 0) > 0)
    parts = [CLIP_LABEL]
    if has_face:
        parts.append("InsightFace 人脸")
    if has_obj:
        parts.append("YOLO 目标")
    result["engine"] = f"深度模型 · {' + '.join(parts)} · {clip.provider_label()}"
    if face_info is not None:
        result["face"] = face_info
    if obj_info is not None:
        result["objects"] = obj_info
    # 评分流水线一次性跑全部 8 个深度适配器（复用 deep_ctx 已算好的中间结果），用其输出生成深度模型卡片
    models = registry.infer_models(img, deep_ctx)
    result["deep_models"] = _deep_cards(
        registry, result, models, aes_source=(aes_out or {}).get("source"), obj_info=obj_info
    )
    if isinstance(result.get("pipeline"), dict):
        result["pipeline"]["aesthetic_score"] = aes
        result["pipeline"]["total_score"] = result["total"]
        result["pipeline"]["auto_pick"] = result["total"] >= 80  # 深度模型下精选门槛更高（配合严格分档）


PEOPLE_MODES = ("portrait", "wedding", "children", "street")


def _apply_face(result: dict, img, mode: str, clip_spec, registry):
    """人物类场景跑真实人脸分析：融合人脸质量进专项层，产出闭眼 / 主体过小问题。"""
    face = getattr(registry, "face", None)
    if mode not in PEOPLE_MODES or face is None or not face.available():
        return None, []
    info = face.analyze(img)
    if not info or info.get("face_count", 0) == 0:
        return info, []
    fq = face.quality_score(info)
    if result["specialized"].get("label"):
        if clip_spec is not None and fq is not None:
            blended = round(0.5 * float(clip_spec) + 0.5 * float(fq), 1)
        else:
            blended = round(float(fq if fq is not None else (clip_spec or 50.0)), 1)
        eye_txt = "有闭眼/眯眼" if info.get("any_closed") else "睁眼正常"
        result["specialized"].update(
            {
                "score": blended,
                "pending": False,
                "source": f"{CLIP_LABEL} + InsightFace 人脸",
                "conclusion": (
                    f"人物质量：检测到 {info['face_count']} 张人脸，主脸占比 "
                    f"{info['main_face_ratio'] * 100:.1f}%，{eye_txt}；融合 CLIP 语义与人脸几何评估。"
                ),
            }
        )
    probs = []
    if info.get("any_closed"):
        op = info["min_openness"]
        sev = "严重" if op < 0.14 else "中度" if op < 0.17 else "轻度"
        pen = {"轻度": 8, "中度": 12, "严重": 16}[sev]
        probs.append(
            _problem(
                "closed_eyes",
                "face",
                "闭眼 / 眯眼",
                sev,
                op * 100,
                pen,
                f"检测到 {info['closed_count']} 张人脸眼睛接近闭合，请确认是否为眨眼瞬间。",
            )
        )
    if info["main_face_ratio"] < 0.008:
        probs.append(
            _problem(
                "subject_small_face",
                "face",
                "人物主体过小",
                "中度",
                info["main_face_ratio"] * 1000,
                7,
                "画面人物占比过小，主体不够突出。",
            )
        )
    return info, probs


def _apply_objects(result: dict, img, registry):
    """Pro 包目标检测：背景杂乱 + 非人物主体过小。仅在选中 Pro 且模型就位时跑。"""
    oe = getattr(registry, "object", None)
    ready = getattr(registry, "object_ready", None)
    if oe is None or ready is None or not ready():
        return None, []
    info = oe.analyze(img)
    if not info or info.get("count", 0) == 0:
        return info, []
    probs = []
    if info.get("cluttered"):
        probs.append(
            _problem(
                "background_clutter",
                "composition",
                "背景杂乱",
                "中度",
                _clip(100 - info["distractor_count"] * 8),
                6,
                f"画面检出 {info['distractor_count']} 个分散物体，背景偏杂乱、易淹没主体。",
            )
        )
    if info.get("person_count", 0) == 0 and info.get("main_ratio", 1.0) < 0.04:
        probs.append(
            _problem(
                "subject_small_obj",
                "composition",
                "主体过小",
                "中度",
                info["main_ratio"] * 1000,
                6,
                f"主体「{info.get('main_label')}」占画面不足 4%，不够突出。",
            )
        )
    return info, probs


def _deep_cards(registry, result: dict, models: dict, aes_source=None, obj_info=None) -> list:
    """诚实的深度模型卡片：直接由 8 个适配器的真实推理输出（registry.infer_models）生成。

    每张卡片标注文档原版模型(doc_model) + 本地实际实现(impl)；适配器返回分数即 score，
    引擎未就绪则 missing。审美卡片按是否启用了 LAION 回归头动态标注来源。"""
    scene = (result.get("pipeline") or {}).get("scene_category") or "—"
    msgs = {
        "technical": "真实算法 · 清晰/曝光/噪点/动态范围/色彩/白平衡",
        "composition": "真实算法 · 主体/平衡/引导线/留白/层次",
        "semantic": f"真实推理 · 场景识别（{scene}）",
        "aesthetic": "真实推理 · " + (aes_source or "CLIP 审美评估"),
        "emotion": "真实推理 · CLIP 零样本情绪/表情评估",
        "narrative": "真实推理 · CLIP 零样本故事性/情境评估",
        "moment": "真实推理 · CLIP 零样本决定性瞬间评估",
    }
    cards = []
    for m in registry.status():
        name = m.get("name")
        out = models.get(name)
        card = {
            "name": name,
            "doc_model": m.get("doc_model"),
            "impl": m.get("impl"),
            "target": m.get("target"),
            "weight_percent": m.get("weight_percent", 0),
        }
        score = out.get("score") if isinstance(out, dict) else None
        if score is not None:
            if name == "face":
                fc = int(out.get("face_count", 0))
                msg = f"真实推理 · 检测 {fc} 张人脸" + (
                    "，有闭眼/眯眼" if out.get("any_closed") else "，睁眼正常"
                )
                # 人脸卡片展示融合到专项层后的分（与综合分一致）
                spec_score = (result.get("specialized") or {}).get("score")
                if spec_score is not None:
                    score = spec_score
            else:
                msg = msgs.get(name) or (out.get("source") if isinstance(out, dict) else None) or m.get("impl")
            card.update(
                {
                    "status": "score",
                    "score": round(float(score), 1),
                    "source": out.get("source") or m.get("impl"),
                    "message": msg,
                }
            )
        else:
            card.update(
                {
                    "status": "missing",
                    "score": None,
                    "message": "对应引擎未就绪（下载 Pro / 放入权重后启用）",
                }
            )
        cards.append(card)
    if obj_info and obj_info.get("count", 0) > 0:  # Pro 目标检测（不在 8 槽位内，单列一张）
        cards.append(
            {
                "name": "object",
                "doc_model": "YOLOv10 目标检测",
                "target": "主体识别 / 背景杂乱",
                "weight_percent": 0,
                "status": "score",
                "score": round(float(obj_info.get("main_ratio", 0.0)) * 100, 1),
                "message": (
                    f"真实推理 · {obj_info['count']} 个目标，主体「{obj_info.get('main_label')}」"
                    + ("，背景杂乱" if obj_info.get("cluttered") else "")
                ),
            }
        )
    return cards
