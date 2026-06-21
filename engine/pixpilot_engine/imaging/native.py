"""C++ 图像引擎桥接层（imaging）。

优先加载已编译的 `pixpilot_image_engine`（native/image_engine，pybind11 扩展）。
扩展未安装时 HAS_NATIVE=False，由 imaging.ops 回退到 PIL/numpy 纯 Python 实现。

C++ 算子约定：输入/输出均为 HxWx3、uint8、RGB 的 numpy 数组。
为与 PIL 的 ImageEnhance 语义对齐（保证修图结果观感不变），影调按
亮度→饱和度→对比度的顺序、PIL 的混合公式实现。
"""

from __future__ import annotations

import numpy as np
from PIL import Image

try:  # 已编译则启用 C++ 引擎
    import pixpilot_image_engine as _native  # type: ignore

    HAS_NATIVE = True
    BACKEND = "cpp"
    VERSION = getattr(_native, "__version__", "unknown")
except Exception:  # 未编译：保持可运行，交给 ops 走 PIL 回退
    _native = None
    HAS_NATIVE = False
    BACKEND = "python"
    VERSION = ""


def backend() -> str:
    return BACKEND


def _to_arr(img: Image.Image) -> np.ndarray:
    if img.mode != "RGB":
        img = img.convert("RGB")
    return np.ascontiguousarray(np.asarray(img, dtype=np.uint8))


def _to_img(arr: np.ndarray) -> Image.Image:
    return Image.fromarray(np.ascontiguousarray(arr.astype(np.uint8)), "RGB")


def adjust_tone(img: Image.Image, brightness: float, saturation: float, contrast: float) -> Image.Image:
    arr = _native.adjust(_to_arr(img), float(brightness), float(contrast), float(saturation))
    return _to_img(arr)


def gaussian_blur(img: Image.Image, radius: float) -> Image.Image:
    arr = _native.gaussian_blur(_to_arr(img), float(radius))
    return _to_img(arr)


def sharpen(img: Image.Image, amount: float) -> Image.Image:
    # PIL Sharpness(amount) ↔ unsharp 掩模：amount=1 不变，>1 增强
    arr = _native.unsharp(_to_arr(img), float(amount), 1.6)
    return _to_img(arr)


def resize(img: Image.Image, width: int, height: int) -> Image.Image:
    arr = _native.resize(_to_arr(img), int(width), int(height))
    return _to_img(arr)


def apply_film_look(rgb: np.ndarray, look) -> np.ndarray:
    """成片风格（相机优化校准）：在 C++ 引擎上单程渲染 float RGB[0,1]。

    rgb: HxWx3 float32，值域 [0,1]，RGB 顺序；返回同形状 float32。
    成片风格渲染的唯一实现：线性光下做曝光/白平衡，再依次通道 gamma →
    黑场 → S 曲线 → 分离色调 → 饱和/自然饱和，单遍像素循环、多线程、
    无 uint8 往返量化，与 Photoshop / Camera Raw 一致。
    """
    src = np.ascontiguousarray(rgb, dtype=np.float32)
    wb = look.wb
    cg = look.channel_gamma
    sh = look.shadow_tint
    hi = look.highlight_tint
    out = _native.apply_film_look(
        src,
        float(wb[0]), float(wb[1]), float(wb[2]), float(look.exposure),
        float(look.black_point), float(look.contrast), float(look.pivot),
        float(cg[0]), float(cg[1]), float(cg[2]),
        float(look.saturation), float(look.vibrance),
        float(sh[0]), float(sh[1]), float(sh[2]),
        float(hi[0]), float(hi[1]), float(hi[2]), float(look.split),
    )
    return np.asarray(out, dtype=np.float32)


def apply_picture_control(rgb: np.ndarray, pc) -> np.ndarray:
    """尼康优化校准（Picture Control）：在 C++ 引擎上用真实参数复刻成片。

    rgb: HxWx3 float32 [0,1]，RGB；pc: imaging.preset_profiles.NikonPC。
    用从 .NP3/.NCP 精确解析出的对比度/亮部/阴影/白黑电平/饱和度/颜色混合器/
    自定义色调曲线渲染，而非任何近似 FilmLook。
    """
    src = np.ascontiguousarray(rgb, dtype=np.float32)
    cm = np.ascontiguousarray(
        pc.color_mixer.reshape(-1) if pc.color_mixer is not None else np.empty(0, np.float32),
        dtype=np.float32,
    )
    curve = pc.tone_curve if pc.tone_curve is not None else np.empty(0, np.float32)
    curve = np.ascontiguousarray(curve, dtype=np.float32)
    out = _native.apply_picture_control(
        src,
        float(pc.contrast), float(pc.highlights), float(pc.shadows),
        float(pc.white_level), float(pc.black_level), float(pc.saturation),
        cm, curve, int(1 if pc.tone_curve is not None else 0),
    )
    return np.asarray(out, dtype=np.float32)


# 「基本编辑」二级模块（曝光/白平衡/颜色分级/颜色混合器/亮度色彩）的参数键。
_GLOBAL_ADJUST_KEYS = (
    "ga_exposure", "ga_wb_temp", "ga_wb_tint", "ga_brightness", "ga_contrast",
    "ga_saturation", "ga_highlights", "ga_shadows", "ga_color_mixer", "ga_color_grading",
)


def global_adjust_active(params: dict) -> bool:
    """params 中是否含有任何会改变画面的全局调整项（白平衡默认 5200K 视为未改）。"""
    for k in _GLOBAL_ADJUST_KEYS:
        if k not in params:
            continue
        v = params[k]
        if k == "ga_wb_temp":
            try:
                if abs(float(v) - 5200.0) > 1.0:
                    return True
            except (TypeError, ValueError):
                pass
            continue
        if isinstance(v, str):
            if v and v not in ("[]", "0"):
                return True
        else:
            try:
                if abs(float(v)) > 1e-6:
                    return True
            except (TypeError, ValueError):
                pass
    return False


def apply_global_adjust(rgb: np.ndarray, params: dict) -> np.ndarray:
    """通用全局调整（基本编辑二级模块）：在 C++ 引擎上作用于 float RGB[0,1]。

    颜色混合器/颜色分级以 JSON 数组字符串传入（params 为扁平 dict）。
    """
    import json

    def f(key: str, default: float = 0.0) -> float:
        try:
            return float(params[key])
        except (KeyError, TypeError, ValueError):
            return default

    def arr(key: str) -> np.ndarray:
        raw = params.get(key)
        if not raw:
            return np.empty(0, np.float32)
        try:
            return np.asarray(json.loads(raw), np.float32).reshape(-1)
        except (ValueError, TypeError):
            return np.empty(0, np.float32)

    src = np.ascontiguousarray(rgb, dtype=np.float32)
    out = _native.apply_global_adjust(
        src,
        f("ga_exposure"), f("ga_wb_temp", 5200.0), f("ga_wb_tint"),
        f("ga_brightness"), f("ga_contrast"), f("ga_saturation"),
        f("ga_highlights"), f("ga_shadows"),
        arr("ga_color_mixer"), arr("ga_color_grading"),
    )
    return np.asarray(out, dtype=np.float32)
