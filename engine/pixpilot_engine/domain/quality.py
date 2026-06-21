"""技术质量评分（骨架阶段，纯 PIL，无模型依赖）。

- 清晰度 sharpness：Laplacian 卷积响应的方差，反映边缘锐度（糊片方差小）。
  在 ≤1024px 的中等尺寸上计算，保留高频细节。
- 曝光 exposure：灰度直方图两端溢出面积，过曝/欠曝越多扣分越多。
- 综合分 total：当前仅清晰度 + 曝光（清晰度权重更高，剔糊片是核心诉求）；
  后续接入构图美学、人脸质量后再扩展权重（见场景模板）。
"""

from __future__ import annotations

import math

from PIL import Image, ImageFilter, ImageStat

LAPLACIAN = ImageFilter.Kernel((3, 3), [0, 1, 0, 1, -4, 1, 0, 1, 0], scale=1, offset=128)
QUALITY_MAX = 1024

# 注：清晰度为全图 Laplacian 方差的粗指标，对大面积平滑/浅景深题材偏低，
# 故废片阈值取保守值，只剔明显重糊；轻糊与正常图交人工复核。
# 精确的「糊片 vs 浅景深」区分留待 IQA 模型（MUSIQ/HyperIQA，见设计文档）。
SHARP_REJECT = 20.0  # 低于此判为明显糊片
EXPOSURE_REJECT = 40.0  # 低于此判为严重过/欠曝


def _sharpness(gray: Image.Image) -> float:
    edges = gray.filter(LAPLACIAN)
    var = ImageStat.Stat(edges).var[0]
    return max(0.0, min(100.0, math.sqrt(var) * 6.0))


def _exposure(gray: Image.Image) -> float:
    h = gray.histogram()
    total = sum(h) or 1
    shadow = sum(h[0:12]) / total
    highlight = sum(h[244:256]) / total
    penalty = (max(0.0, shadow - 0.05) + max(0.0, highlight - 0.05)) * 180.0
    return max(0.0, min(100.0, 100.0 - penalty))


def compute_quality(img: Image.Image) -> dict:
    src = img
    if max(img.size) > QUALITY_MAX:
        src = img.copy()
        src.thumbnail((QUALITY_MAX, QUALITY_MAX))
    gray = src.convert("L")
    s = _sharpness(gray)
    e = _exposure(gray)
    total = round(0.6 * s + 0.4 * e, 1)
    return {"sharpness": round(s, 1), "exposure": round(e, 1), "total": total}


def classify(score: dict, in_group: bool, is_rep: bool) -> str:
    """按综合评分分层：90+ 收藏候选、80~90 精选、60~80 待定、60- 废片。"""
    t = score.get("total") or 0.0
    if t >= 80.0:
        return "pick"
    if t > 60.0:
        return "maybe"
    return "reject"
