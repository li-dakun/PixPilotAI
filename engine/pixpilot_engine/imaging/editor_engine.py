"""PhotoMind AI 核心修图引擎（本地、纯算法）。

参考冰淇淋修图的参数体系，用 OpenCV/numpy 自研实现常见、公开的修图算法：
基础调色 / 曲线 / HSL / LUT 滤镜 / 人脸感知磨皮（高低频·中性灰·水润·表面）/
祛瑕疵 / 肤色 / 锐化 / 瘦脸轻形变。不复用任何第三方应用的专有代码或模型权重。

所有参数为语义键，取值约定：
  ±类（temp/exposure/contrast/...）: [-100, 100]，0 为不变
  强度类（skin_hf/blemish/...）:      [0, 100]，0 为不变
"""

from __future__ import annotations

import cv2
import numpy as np

# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------

_FACE_CASCADE: cv2.CascadeClassifier | None = None


def _face_cascade() -> cv2.CascadeClassifier | None:
    global _FACE_CASCADE
    if _FACE_CASCADE is None:
        try:
            path = cv2.data.haarcascades + "haarcascade_frontalface_default.xml"
            cc = cv2.CascadeClassifier(path)
            _FACE_CASCADE = cc if not cc.empty() else cv2.CascadeClassifier()
        except Exception:
            _FACE_CASCADE = cv2.CascadeClassifier()
    return None if _FACE_CASCADE.empty() else _FACE_CASCADE


def _f(params: dict, key: str, default: float = 0.0) -> float:
    try:
        return float(params.get(key, default))
    except (TypeError, ValueError):
        return default


def _has_any(params: dict, keys: list[str]) -> bool:
    return any(abs(_f(params, k)) > 0.01 for k in keys)


def detect_faces(bgr: np.ndarray) -> list[tuple[int, int, int, int]]:
    cc = _face_cascade()
    if cc is None:
        return []
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    h = gray.shape[0]
    faces = cc.detectMultiScale(gray, 1.15, 5, minSize=(max(48, h // 18), max(48, h // 18)))
    return [tuple(int(v) for v in f) for f in faces]


def skin_mask(bgr: np.ndarray, faces: list[tuple[int, int, int, int]]) -> np.ndarray:
    """生成皮肤蒙版：肤色阈值(YCrCb) ∩ 人脸/身体区域的椭圆引导，柔化边缘。返回 float32 [0,1]。"""
    h, w = bgr.shape[:2]
    ycrcb = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb)
    cr, cb = ycrcb[:, :, 1], ycrcb[:, :, 2]
    skin = ((cr > 135) & (cr < 180) & (cb > 85) & (cb < 135)).astype(np.float32)

    if faces:
        region = np.zeros((h, w), np.float32)
        for fx, fy, fw, fh in faces:
            cx, cy = fx + fw / 2, fy + fh / 2
            ax, ay = fw * 0.62, fh * 0.78
            cv2.ellipse(region, (int(cx), int(cy)), (int(ax), int(ay)), 0, 0, 360, 1.0, -1)
        # 人脸下方延伸到颈/胸（身体皮肤）
        region = cv2.GaussianBlur(region, (0, 0), max(2.0, min(w, h) / 90))
        skin = skin * np.clip(region * 1.4, 0, 1)

    skin = cv2.morphologyEx(skin, cv2.MORPH_OPEN, np.ones((3, 3), np.uint8))
    skin = cv2.GaussianBlur(skin, (0, 0), max(2.0, min(w, h) / 120))
    return np.clip(skin, 0, 1)


def _luma(bgr: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0


def _smooth_band(x: np.ndarray, lo: float, hi: float) -> np.ndarray:
    """平滑的区间隶属度（用于高光/阴影等亮度分区），返回 [0,1]。"""
    t = np.clip((x - lo) / max(1e-5, hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


# ---------------------------------------------------------------------------
# 1) 基础调色
# ---------------------------------------------------------------------------


def apply_basic(bgr: np.ndarray, p: dict) -> np.ndarray:
    img = bgr.astype(np.float32) / 255.0

    exposure = _f(p, "exposure") / 100.0
    if abs(exposure) > 1e-3:
        img *= 2.0**exposure

    brightness = _f(p, "brightness") / 100.0
    if abs(brightness) > 1e-3:
        img += brightness * 0.25

    # 色温/色调（暖冷 / 绿品红）
    temp = _f(p, "temp") / 100.0
    tint = _f(p, "tint") / 100.0
    if abs(temp) > 1e-3 or abs(tint) > 1e-3:
        img[:, :, 2] += temp * 0.12  # R
        img[:, :, 0] -= temp * 0.12  # B
        img[:, :, 1] -= tint * 0.10  # G（负=偏品红）

    img = np.clip(img, 0, 1)
    luma = 0.114 * img[:, :, 0] + 0.587 * img[:, :, 1] + 0.299 * img[:, :, 2]

    # 高光 / 阴影 / 白色 / 黑色（按亮度分区加权）
    highlights = _f(p, "highlights") / 100.0
    shadows = _f(p, "shadows") / 100.0
    whites = _f(p, "whites") / 100.0
    blacks = _f(p, "blacks") / 100.0
    if abs(highlights) > 1e-3:
        m = _smooth_band(luma, 0.5, 1.0)[:, :, None]
        img += highlights * 0.5 * m
    if abs(shadows) > 1e-3:
        m = _smooth_band(1.0 - luma, 0.5, 1.0)[:, :, None]
        img += shadows * 0.5 * m
    if abs(whites) > 1e-3:
        m = _smooth_band(luma, 0.7, 1.0)[:, :, None]
        img += whites * 0.3 * m
    if abs(blacks) > 1e-3:
        m = _smooth_band(1.0 - luma, 0.7, 1.0)[:, :, None]
        img -= blacks * 0.3 * m
    img = np.clip(img, 0, 1)

    # 对比度（绕中灰）
    contrast = _f(p, "contrast") / 100.0
    if abs(contrast) > 1e-3:
        img = np.clip((img - 0.5) * (1.0 + contrast * 0.8) + 0.5, 0, 1)

    # 饱和度 / 自然饱和度
    sat = _f(p, "saturation") / 100.0
    vib = _f(p, "vibrance") / 100.0
    hue = _f(p, "hue") / 100.0 * 30.0
    if abs(sat) > 1e-3 or abs(vib) > 1e-3 or abs(hue) > 1e-3:
        hsv = cv2.cvtColor((img * 255).astype(np.uint8), cv2.COLOR_BGR2HSV).astype(np.float32)
        s = hsv[:, :, 1] / 255.0
        if abs(sat) > 1e-3:
            s *= 1.0 + sat
        if abs(vib) > 1e-3:
            # 自然饱和度：低饱和区域增益更大，保护已高饱和（肤色）
            s += vib * (1.0 - s) * 0.9
        if abs(hue) > 1e-3:
            hsv[:, :, 0] = (hsv[:, :, 0] + hue / 2.0) % 180.0
        hsv[:, :, 1] = np.clip(s, 0, 1) * 255.0
        img = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32) / 255.0

    return np.clip(img * 255.0, 0, 255).astype(np.uint8)


# ---------------------------------------------------------------------------
# 2) 曲线（高光/亮调/暗调/阴影 四段）
# ---------------------------------------------------------------------------


def apply_curve(bgr: np.ndarray, p: dict) -> np.ndarray:
    keys = ["curve_hi", "curve_light", "curve_dark", "curve_shadow"]
    if not _has_any(p, keys):
        return bgr
    centers = {"curve_shadow": 0.12, "curve_dark": 0.37, "curve_light": 0.63, "curve_hi": 0.88}
    x = np.linspace(0, 1, 256, dtype=np.float32)
    delta = np.zeros_like(x)
    for k, c in centers.items():
        amt = _f(p, k) / 100.0
        if abs(amt) > 1e-3:
            delta += amt * 0.35 * np.exp(-((x - c) ** 2) / (2 * 0.16**2))
    lut = np.clip((x + delta) * 255.0, 0, 255).astype(np.uint8)
    return cv2.LUT(bgr, lut)


# ---------------------------------------------------------------------------
# 3) HSL（8 色相通道 × 色相/饱和/明亮）
# ---------------------------------------------------------------------------

# 色相中心（OpenCV H ∈ [0,180]）
_HSL_HUES = {
    "red": 0,
    "orange": 15,
    "yellow": 30,
    "green": 60,
    "lightgreen": 75,
    "blue": 110,
    "purple": 140,
    "magenta": 165,
}


def apply_hsl(bgr: np.ndarray, p: dict) -> np.ndarray:
    keys = [f"hsl_{c}_{a}" for c in _HSL_HUES for a in ("h", "s", "l")]
    if not _has_any(p, keys):
        return bgr
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)
    H, S, V = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
    for color, center in _HSL_HUES.items():
        dh, ds, dl = _f(p, f"hsl_{color}_h"), _f(p, f"hsl_{color}_s"), _f(p, f"hsl_{color}_l")
        if abs(dh) < 0.01 and abs(ds) < 0.01 and abs(dl) < 0.01:
            continue
        diff = np.abs(((H - center + 90) % 180) - 90)
        w = np.clip(1.0 - diff / 22.0, 0, 1)  # 三角带权
        if abs(dh) > 0.01:
            H = (H + w * (dh / 100.0) * 15.0) % 180
        if abs(ds) > 0.01:
            S = np.clip(S * (1.0 + w * (ds / 100.0)), 0, 255)
        if abs(dl) > 0.01:
            V = np.clip(V * (1.0 + w * (dl / 100.0) * 0.6), 0, 255)
    hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2] = H, S, V
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)


# ---------------------------------------------------------------------------
# 4) LUT 滤镜（内置合成胶片风 + 强度混合；亦支持外部 .cube）
# ---------------------------------------------------------------------------


def _builtin_lut(name: str) -> np.ndarray | None:
    """返回 256x1x3(BGR) 一维 LUT，近似几种常见调色风格。"""
    x = np.linspace(0, 1, 256, dtype=np.float32)
    if name in ("none", "", None):
        return None
    if name == "bright":  # 明亮通透
        r = np.clip(x**0.88 + 0.04, 0, 1)
        g = np.clip(x**0.92 + 0.03, 0, 1)
        b = np.clip(x**0.98, 0, 1)
    elif name == "cream":  # 奶油
        r = np.clip(x**0.85 + 0.05, 0, 1)
        g = np.clip(x**0.9 + 0.03, 0, 1)
        b = np.clip(x**1.05, 0, 1)
    elif name == "teal":  # 青橙
        r = np.clip(x**0.9 + 0.03, 0, 1)
        g = np.clip(x**1.0, 0, 1)
        b = np.clip(x**1.12 + 0.02, 0, 1)
    elif name == "retro":  # 复古
        r = np.clip(x**0.95 + 0.06, 0, 1)
        g = np.clip(x**1.02 + 0.02, 0, 1)
        b = np.clip(x**1.15, 0, 1)
    elif name == "gray":  # 灰调（低饱和由调用方处理，这里压对比）
        r = g = b = np.clip((x - 0.5) * 0.82 + 0.5 + 0.02, 0, 1)
    else:
        return None
    lut = np.stack([b, g, r], axis=1) * 255.0
    return lut.reshape(256, 1, 3).astype(np.uint8)


def _global_adjust_stage(bgr: np.ndarray, p: dict) -> np.ndarray:
    """「基本编辑」二级模块（曝光/白平衡/颜色分级/颜色混合器/亮度色彩）后置全局调整。

    作用于任意预设之后；无任何调整项或 C++ 引擎不可用时原样返回。
    """
    from . import native

    if not native.HAS_NATIVE or not native.global_adjust_active(p):
        return bgr
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    rgb = native.apply_global_adjust(rgb, p)
    return cv2.cvtColor((np.clip(rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2BGR)


def apply_filter(bgr: np.ndarray, p: dict) -> np.ndarray:
    intensity = max(0.0, min(1.0, _f(p, "lut_intensity", 100.0) / 100.0))

    from . import preset_profiles

    # 导入的相机滤镜/胶片模拟/创意风格配置文件：优先真实解析并应用该文件本身。
    preset_path = p.get("preset_path")
    if preset_path:
        prof = preset_profiles.load_profile(str(preset_path), str(p.get("preset_format", "")))
        if prof is None or prof.is_empty():
            prof = preset_profiles.brand_fallback_profile(str(p.get("preset_brand", "未分类")))
        # 右侧栏动态调整：把 nik_* 覆盖到尼康优化校准参数（在副本上，不污染缓存）。
        prof = preset_profiles.with_nikon_overrides(prof, p)
        return _global_adjust_stage(preset_profiles.apply_profile(bgr, prof, intensity), p)

    # 内置命名风格：统一走成片风格引擎（白平衡 + S 曲线 + 分离色调 + 饱和）。
    look_name = p.get("look")
    if look_name:
        prof = preset_profiles.named_look_profile(str(look_name))
        if prof is not None:
            return _global_adjust_stage(preset_profiles.apply_profile(bgr, prof, intensity), p)

    name = str(p.get("lut", "none") or "none")
    lut = _builtin_lut(name)
    if lut is None or intensity <= 0:
        return _global_adjust_stage(bgr, p)
    graded = bgr.copy()
    for c in range(3):
        graded[:, :, c] = cv2.LUT(bgr[:, :, c], lut[:, 0, c])
    if name == "gray":
        hsv = cv2.cvtColor(graded, cv2.COLOR_BGR2HSV)
        hsv[:, :, 1] = (hsv[:, :, 1] * 0.25).astype(np.uint8)
        graded = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)
    return _global_adjust_stage(cv2.addWeighted(graded, intensity, bgr, 1 - intensity, 0), p)


# ---------------------------------------------------------------------------
# 5) 皮肤：磨皮（高低频/中性灰/水润/表面）+ 祛瑕疵 + 肤色
# ---------------------------------------------------------------------------


def apply_skin(bgr: np.ndarray, p: dict, mask: np.ndarray) -> np.ndarray:
    smooth_keys = [
        "skin_hf",
        "skin_lf",
        "skin_neutral",
        "skin_moist",
        "skin_surface",
        "blemish",
        "spot",
        "acne",
        "dark_circle",
        "nasolabial",
    ]
    color_keys = ["whiten", "ruddy", "translucent", "skin_temp", "skin_tint", "gloss"]
    if not _has_any(p, smooth_keys + color_keys):
        return bgr

    img = bgr.copy()
    m3 = mask[:, :, None]

    # —— 祛瑕疵：在皮肤区域做保边平滑，weight 取祛斑/祛痘/总开关 —— #
    blemish = max(_f(p, "blemish"), _f(p, "spot"), _f(p, "acne")) / 100.0
    if blemish > 0:
        d = int(5 + blemish * 6)
        cleaned = cv2.bilateralFilter(img, d, 35 + blemish * 45, 9 + blemish * 9)
        w = np.clip(m3 * (0.35 + 0.55 * blemish), 0, 1)
        img = (cleaned * w + img * (1 - w)).astype(np.uint8)

    # —— 高低频磨皮：低频(大尺度色块)保留，高频(纹理)按需削弱 —— #
    lf = _f(p, "skin_lf") / 100.0
    hf = _f(p, "skin_hf") / 100.0
    surface = _f(p, "skin_surface") / 100.0
    moist = _f(p, "skin_moist") / 100.0
    smooth_amt = max(lf, surface, moist)
    if smooth_amt > 0 or abs(hf) > 0:
        base = cv2.bilateralFilter(img, 9, 60, 13)  # 低频基底（保边）
        detail = img.astype(np.int16) - base.astype(np.int16)  # 高频细节
        hf_gain = 1.0 - np.clip(max(0.0, lf) * 0.6 + surface * 0.5, 0, 0.9)
        if hf < 0:
            hf_gain *= 1.0 + hf  # 高频<0：进一步削纹理
        elif hf > 0:
            hf_gain *= 1.0 + hf * 0.5  # 高频>0：增强质感
        recon = np.clip(base.astype(np.float32) + detail * hf_gain, 0, 255)
        if moist > 0:  # 水润：轻微提亮+柔光
            recon = np.clip(recon * (1 + moist * 0.05) + moist * 6, 0, 255)
        w = np.clip(m3 * (0.3 + 0.6 * smooth_amt), 0, 1)
        img = (recon * w + img * (1 - w)).astype(np.uint8)

    # —— 中性灰磨皮：对皮肤亮度做低频均衡（淡化斑驳明暗） —— #
    neutral = _f(p, "skin_neutral") / 100.0
    if neutral > 0:
        lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
        L = lab[:, :, 0]
        Lbig = cv2.GaussianBlur(L, (0, 0), max(3.0, min(img.shape[:2]) / 50))
        target = cv2.GaussianBlur(L, (0, 0), max(8.0, min(img.shape[:2]) / 14))
        evened = L + (target - Lbig) * neutral * 0.8
        lab[:, :, 0] = np.clip(evened, 0, 255)
        recon = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)
        w = np.clip(m3 * neutral, 0, 1)
        img = (recon * w + img * (1 - w)).astype(np.uint8)

    # —— 黑眼圈 / 法令纹：暗区轻微提亮（皮肤蒙版内） —— #
    dark = max(_f(p, "dark_circle"), _f(p, "nasolabial")) / 100.0
    if dark > 0:
        lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).astype(np.float32)
        L = lab[:, :, 0]
        local = cv2.GaussianBlur(L, (0, 0), max(4.0, min(img.shape[:2]) / 40))
        deficit = np.clip(local - L, 0, 40)  # 比邻域暗的部分
        lab[:, :, 0] = np.clip(L + deficit * dark * 0.7, 0, 255)
        recon = cv2.cvtColor(lab.astype(np.uint8), cv2.COLOR_LAB2BGR)
        w = np.clip(m3 * dark, 0, 1)
        img = (recon * w + img * (1 - w)).astype(np.uint8)

    # —— 肤色：美白/红润/透亮/色温色调（皮肤蒙版内） —— #
    whiten = _f(p, "whiten") / 100.0
    ruddy = _f(p, "ruddy") / 100.0
    translucent = _f(p, "translucent") / 100.0
    s_temp = _f(p, "skin_temp") / 100.0
    s_tint = _f(p, "skin_tint") / 100.0
    if _has_any(p, ["whiten", "ruddy", "translucent", "skin_temp", "skin_tint"]):
        f = img.astype(np.float32)
        if whiten > 0:
            f = np.clip(f + whiten * 26, 0, 255)
        if translucent > 0:
            base = cv2.bilateralFilter(img, 7, 40, 9).astype(np.float32)
            f = np.clip(f + (f - base) * 0 + translucent * 10, 0, 255)  # 提亮通透
            f = np.clip(f * (1 + translucent * 0.04), 0, 255)
        if ruddy > 0:
            f[:, :, 2] = np.clip(f[:, :, 2] + ruddy * 16, 0, 255)  # R↑
            f[:, :, 0] = np.clip(f[:, :, 0] - ruddy * 6, 0, 255)  # B↓
        if abs(s_temp) > 1e-3:
            f[:, :, 2] = np.clip(f[:, :, 2] + s_temp * 14, 0, 255)
            f[:, :, 0] = np.clip(f[:, :, 0] - s_temp * 14, 0, 255)
        if abs(s_tint) > 1e-3:
            f[:, :, 1] = np.clip(f[:, :, 1] - s_tint * 12, 0, 255)
        w = np.clip(m3, 0, 1)
        img = (f * w + img.astype(np.float32) * (1 - w)).astype(np.uint8)

    return img


# ---------------------------------------------------------------------------
# 6) 清晰度 / 锐化 / 细节
# ---------------------------------------------------------------------------


def apply_clarity(bgr: np.ndarray, p: dict) -> np.ndarray:
    clarity = _f(p, "clarity") / 100.0
    sharpen = _f(p, "sharpen") / 100.0
    detail = _f(p, "detail") / 100.0
    img = bgr.astype(np.float32)
    if clarity > 0:  # 局部对比（大半径 unsharp）
        blur = cv2.GaussianBlur(img, (0, 0), max(3.0, min(bgr.shape[:2]) / 60))
        img = np.clip(img + (img - blur) * clarity * 0.7, 0, 255)
    elif clarity < 0:
        soft = cv2.bilateralFilter(img.astype(np.uint8), 9, 45, 11).astype(np.float32)
        img = np.clip(img * (1.0 + clarity) + soft * (-clarity), 0, 255)
    if sharpen < 0 or detail < 0:
        soften = min(0.85, max(-sharpen, -detail * 0.6))
        blur = cv2.GaussianBlur(img, (0, 0), 1.2)
        img = np.clip(img * (1.0 - soften) + blur * soften, 0, 255)
    if sharpen > 0 or detail > 0:
        amt = sharpen + detail * 0.6
        blur = cv2.GaussianBlur(img, (0, 0), 1.1)
        img = np.clip(img + (img - blur) * amt, 0, 255)
    return img.astype(np.uint8)


def apply_detail_and_optics(bgr: np.ndarray, p: dict) -> np.ndarray:
    """降噪/颗粒、构图矫正与轻量镜头校正；所有参数均为非破坏式预览。"""
    out = bgr
    denoise = max(0.0, _f(p, "denoise") / 100.0)
    if denoise > 1e-3:
        filtered = cv2.bilateralFilter(out, 5 + int(denoise * 6) // 2 * 2, 25 + denoise * 55, 7 + denoise * 9)
        out = cv2.addWeighted(filtered, min(1.0, denoise), out, 1.0 - min(1.0, denoise), 0)

    grain = max(0.0, _f(p, "grain") / 100.0)
    if grain > 1e-3:
        rng = np.random.default_rng(20260620)
        noise = rng.normal(0.0, 8.0 * grain, out.shape[:2]).astype(np.float32)[:, :, None]
        out = np.clip(out.astype(np.float32) + noise, 0, 255).astype(np.uint8)

    h, w = out.shape[:2]
    distortion = _f(p, "distortion")
    if abs(distortion) > 1e-5:
        yy, xx = np.indices((h, w), dtype=np.float32)
        nx = (xx - w * 0.5) / max(w * 0.5, 1.0)
        ny = (yy - h * 0.5) / max(h * 0.5, 1.0)
        r2 = nx * nx + ny * ny
        factor = 1.0 + distortion * r2
        map_x = (nx * factor * w * 0.5 + w * 0.5).astype(np.float32)
        map_y = (ny * factor * h * 0.5 + h * 0.5).astype(np.float32)
        out = cv2.remap(out, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)

    angle = _f(p, "rotate")
    if abs(angle) > 1e-3:
        matrix = cv2.getRotationMatrix2D((w * 0.5, h * 0.5), angle, 1.0)
        out = cv2.warpAffine(out, matrix, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT_101)

    vignette = _f(p, "vignette") / 100.0
    if abs(vignette) > 1e-3:
        y = np.linspace(-1.0, 1.0, h, dtype=np.float32)[:, None]
        x = np.linspace(-1.0, 1.0, w, dtype=np.float32)[None, :]
        edge = np.clip((x * x + y * y) / 2.0, 0.0, 1.0)[:, :, None]
        gain = 1.0 - vignette * edge * 0.75
        out = np.clip(out.astype(np.float32) * gain, 0, 255).astype(np.uint8)
    return out


# ---------------------------------------------------------------------------
# 7) 眼神增强 / 瘦脸（轻量、人脸框引导，近似）
# ---------------------------------------------------------------------------


def apply_eye_bright(bgr: np.ndarray, p: dict, faces: list) -> np.ndarray:
    amt = _f(p, "eye_bright") / 100.0
    if amt <= 0 or not faces:
        return bgr
    img = bgr.copy()
    for fx, fy, fw, fh in faces:
        ey0, ey1 = fy + int(fh * 0.30), fy + int(fh * 0.52)
        ex0, ex1 = fx + int(fw * 0.12), fx + int(fw * 0.88)
        roi = img[ey0:ey1, ex0:ex1].astype(np.float32)
        if roi.size == 0:
            continue
        gray = cv2.cvtColor(roi.astype(np.uint8), cv2.COLOR_BGR2GRAY)
        whites = (_smooth_band(gray.astype(np.float32) / 255.0, 0.55, 0.95))[:, :, None]
        roi = np.clip(roi + whites * amt * 40, 0, 255)
        img[ey0:ey1, ex0:ex1] = roi.astype(np.uint8)
    return img


def apply_face_slim(bgr: np.ndarray, p: dict, faces: list) -> np.ndarray:
    """瘦脸：以人脸框为中心，对脸颊两侧做水平向内挤压（近似液化）。"""
    amt = _f(p, "face_slim") / 100.0
    if amt <= 0 or not faces:
        return bgr
    h, w = bgr.shape[:2]
    map_x, map_y = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    for fx, fy, fw, fh in faces:
        cx, cy = fx + fw / 2.0, fy + fh * 0.62
        radius = fw * 0.95
        strength = amt * fw * 0.10
        dx = map_x - cx
        dy = map_y - cy
        dist = np.sqrt(dx * dx + dy * dy) + 1e-6
        within = dist < radius
        falloff = np.clip(1.0 - dist / radius, 0, 1) ** 1.5
        # 仅水平方向、按符号向中心挤压
        push = strength * falloff * np.sign(dx) * within
        map_x = map_x - push * (np.abs(dy) < fh * 0.6)
    return cv2.remap(bgr, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


# ---------------------------------------------------------------------------
# 8) 精细五官重塑 + 妆容（基于 InsightFace 106 关键点）
# ---------------------------------------------------------------------------

# 106 点语义分组（经实测标定，见 face_engine.py）
LMK_CONTOUR = list(range(0, 33))
LMK_EYE_L = list(range(33, 43))
LMK_BROW_L = list(range(43, 52))
LMK_NOSE = list(range(72, 87))
LMK_LIPS = list(range(52, 72))
LMK_EYE_R = list(range(87, 97))
LMK_BROW_R = list(range(97, 106))

RESHAPE_KEYS = [
    "eye_size",
    "eye_size_l",
    "eye_size_r",
    "face_slim",
    "face_slim_l",
    "face_slim_r",
    "nose_width",
    "mouth_size",
    "chin",
    "slim_temple",
]
MAKEUP_KEYS = ["lipstick", "blush", "eyeshadow", "brow", "pupil"]


def _hex_to_bgr(s: str, default=(60, 60, 200)) -> tuple:
    try:
        s = s.lstrip("#")
        r, g, b = int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
        return (b, g, r)
    except Exception:
        return default


def _smoothstep_falloff(gx, gy, cx, cy, r) -> np.ndarray:
    d = np.sqrt((gx - cx) ** 2 + (gy - cy) ** 2) / max(1.0, r)
    return np.clip(1.0 - d, 0, 1) ** 2


def landmark_reshape(bgr: np.ndarray, faces: list, p: dict) -> np.ndarray:
    """用 106 关键点做局部网格形变：大眼/瘦脸/瘦鼻/嘴型/下巴。累积位移后一次 remap。"""
    if not faces or not _has_any(p, RESHAPE_KEYS):
        return bgr
    h, w = bgr.shape[:2]
    gx, gy = np.meshgrid(np.arange(w, dtype=np.float32), np.arange(h, dtype=np.float32))
    dx = np.zeros((h, w), np.float32)
    dy = np.zeros((h, w), np.float32)

    # 左右独立：eye_size_l/r、face_slim_l/r 优先；未设时回退到合并值 eye_size/face_slim
    eye_l = (_f(p, "eye_size_l") or _f(p, "eye_size")) / 100.0
    eye_r = (_f(p, "eye_size_r") or _f(p, "eye_size")) / 100.0
    face_l = (_f(p, "face_slim_l") or _f(p, "face_slim")) / 100.0
    face_r = (_f(p, "face_slim_r") or _f(p, "face_slim")) / 100.0
    nose_s = _f(p, "nose_width") / 100.0
    mouth_s = _f(p, "mouth_size") / 100.0
    chin_s = _f(p, "chin") / 100.0
    temple_s = _f(p, "slim_temple") / 100.0

    for face in faces:
        lmk = np.asarray(face["lmk"], np.float32)
        kps = np.asarray(face["kps"], np.float32)
        x0, y0, x1, y1 = face["bbox"]
        fw, fh = max(1.0, x1 - x0), max(1.0, y1 - y0)
        cx_axis = float(kps[2, 0]) if len(kps) > 2 else (x0 + fw / 2)

        # 大眼：左右眼分别以眼心为中心放大（采样向中心收缩）
        for idxs, amt in ((LMK_EYE_L, eye_l), (LMK_EYE_R, eye_r)):
            if abs(amt) <= 1e-3:
                continue
            c = lmk[idxs].mean(0)
            r = max(np.linalg.norm(lmk[idxs] - c, axis=1).max() * 1.9, fw * 0.09)
            fall = _smoothstep_falloff(gx, gy, c[0], c[1], r)
            dx -= amt * 0.55 * fall * (gx - c[0])
            dy -= amt * 0.55 * fall * (gy - c[1])

        # 嘴型：嘴心放大/缩小
        if abs(mouth_s) > 1e-3:
            c = lmk[LMK_LIPS].mean(0)
            r = max(np.linalg.norm(lmk[LMK_LIPS] - c, axis=1).max() * 1.8, fw * 0.12)
            fall = _smoothstep_falloff(gx, gy, c[0], c[1], r)
            dx -= mouth_s * 0.22 * fall * (gx - c[0])
            dy -= mouth_s * 0.22 * fall * (gy - c[1])

        # 瘦鼻：鼻翼两侧向中线挤压
        if nose_s > 1e-3:
            c = lmk[LMK_NOSE].mean(0)
            r = fw * 0.18
            yb = np.clip(1 - np.abs(gy - c[1]) / (fh * 0.16), 0, 1) ** 1.5
            xw = np.clip(np.abs(gx - c[0]) / (fw * 0.12), 0, 1.2)
            outer = np.clip(1.4 - np.abs(gx - c[0]) / r, 0, 1)
            dx += nose_s * fw * 0.05 * np.sign(gx - c[0]) * xw * yb * outer

        # 瘦脸：左右脸颊带分别向中线收（采样向外 → 脸变窄）
        if face_l > 1e-3 or face_r > 1e-3:
            cyc = y0 + fh * 0.62
            halfw = fw * 0.55
            yb = np.clip(1 - np.abs(gy - cyc) / (fh * 0.42), 0, 1) ** 1.4
            xw = np.clip(np.abs(gx - cx_axis) / halfw, 0, 1)
            outer = np.clip(1.5 - np.abs(gx - cx_axis) / (halfw * 1.35), 0, 1)
            side = np.where(gx < cx_axis, face_l, face_r).astype(np.float32)  # 图像左=左脸
            dx += side * fw * 0.11 * np.sign(gx - cx_axis) * xw * yb * outer

        # 瘦太阳穴：上脸两侧
        if temple_s > 1e-3:
            cyc = y0 + fh * 0.34
            halfw = fw * 0.5
            yb = np.clip(1 - np.abs(gy - cyc) / (fh * 0.22), 0, 1) ** 1.4
            xw = np.clip(np.abs(gx - cx_axis) / halfw, 0, 1)
            outer = np.clip(1.5 - np.abs(gx - cx_axis) / (halfw * 1.3), 0, 1)
            dx += temple_s * fw * 0.08 * np.sign(gx - cx_axis) * xw * yb * outer

        # 下巴：下巴尖区域上移(变短)/下移(变长)
        if abs(chin_s) > 1e-3:
            chin_pt = lmk[LMK_CONTOUR][np.argmax(lmk[LMK_CONTOUR][:, 1])]
            r = fw * 0.32
            fall = _smoothstep_falloff(gx, gy, chin_pt[0], chin_pt[1], r)
            dy += chin_s * fh * 0.10 * fall

    if not (np.any(dx) or np.any(dy)):
        return bgr
    return cv2.remap(bgr, gx + dx, gy + dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)


def _poly_mask(shape, pts: np.ndarray, feather: float, dilate: float = 0.0) -> np.ndarray:
    m = np.zeros(shape[:2], np.float32)
    hull = cv2.convexHull(pts.astype(np.int32))
    cv2.fillConvexPoly(m, hull, 1.0)
    if dilate > 0:
        k = max(1, int(dilate))
        m = cv2.dilate(m, np.ones((k, k), np.uint8))
    if feather > 0:
        m = cv2.GaussianBlur(m, (0, 0), feather)
    return np.clip(m, 0, 1)


def apply_makeup(bgr: np.ndarray, faces: list, p: dict) -> np.ndarray:
    """基于关键点区域上妆：口红 / 腮红 / 眼影 / 眉毛。HSV 内换色保亮度，自然不糊。"""
    if not faces or not _has_any(p, MAKEUP_KEYS):
        return bgr
    h, w = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV).astype(np.float32)

    def tint(mask: np.ndarray, color_bgr: tuple, alpha: float, sat_boost=0.9, val_mul=1.0):
        if alpha <= 0:
            return
        px = np.uint8([[list(color_bgr)]])
        th, ts, _tv = cv2.cvtColor(px, cv2.COLOR_BGR2HSV)[0, 0].astype(np.float32)
        a = np.clip(mask * alpha, 0, 1)
        H, S, V = hsv[:, :, 0], hsv[:, :, 1], hsv[:, :, 2]
        dh = ((th - H + 90) % 180) - 90
        hsv[:, :, 0] = (H + dh * a) % 180
        hsv[:, :, 1] = np.clip(S + a * (ts * sat_boost - S), 0, 255)
        if val_mul != 1.0:
            hsv[:, :, 2] = np.clip(V * (1 - a * (1 - val_mul)), 0, 255)

    for face in faces:
        lmk = np.asarray(face["lmk"], np.float32)
        kps = np.asarray(face["kps"], np.float32)
        x0, y0, x1, y1 = face["bbox"]
        fw, fh = max(1.0, x1 - x0), max(1.0, y1 - y0)

        lip = _f(p, "lipstick") / 100.0
        if lip > 0:
            mask = _poly_mask(bgr.shape, lmk[LMK_LIPS], fw * 0.012)
            tint(mask, _hex_to_bgr(str(p.get("lipstick_color", "#c0392b"))), lip * 0.85, 0.95, 0.96)

        eye = _f(p, "eyeshadow") / 100.0
        if eye > 0:
            for idxs, brow in ((LMK_EYE_L, LMK_BROW_L), (LMK_EYE_R, LMK_BROW_R)):
                ec = lmk[idxs].mean(0)
                bc = lmk[brow].mean(0)
                # 眼影：眼睑与眉之间的带
                pts = np.vstack([lmk[idxs], (lmk[idxs] + (bc - ec) * 0.9)])
                mask = _poly_mask(bgr.shape, pts, fw * 0.02)
                tint(mask, _hex_to_bgr(str(p.get("eyeshadow_color", "#7a4b6b"))), eye * 0.5, 0.7, 0.94)

        blush = _f(p, "blush") / 100.0
        if blush > 0:
            mask = np.zeros((h, w), np.float32)
            for sgn in (-1, 1):
                cxp = kps[2, 0] + sgn * fw * 0.26
                cyp = y0 + fh * 0.58
                cv2.ellipse(mask, (int(cxp), int(cyp)), (int(fw * 0.16), int(fh * 0.11)), 0, 0, 360, 1.0, -1)
            mask = cv2.GaussianBlur(mask, (0, 0), fw * 0.05)
            tint(mask, _hex_to_bgr(str(p.get("blush_color", "#e87a7a"))), blush * 0.4, 0.55, 1.0)

        brow_amt = _f(p, "brow") / 100.0
        if brow_amt > 0:
            mask = np.zeros((h, w), np.float32)
            for bidx in (LMK_BROW_L, LMK_BROW_R):
                cv2.fillConvexPoly(mask, cv2.convexHull(lmk[bidx].astype(np.int32)), 1.0)
            mask = cv2.GaussianBlur(mask, (0, 0), fw * 0.008)
            tint(mask, (30, 30, 40), brow_amt * 0.5, 0.3, 0.7)

        # 美瞳：仅给虹膜中间调换色（避开瞳孔黑与巩膜白，保留眼神光）
        pupil = _f(p, "pupil") / 100.0
        if pupil > 0:
            v01 = hsv[:, :, 2] / 255.0
            vband = _smooth_band(v01, 0.05, 0.18) * (1.0 - _smooth_band(v01, 0.50, 0.74))
            for idxs in (LMK_EYE_L, LMK_EYE_R):
                c = lmk[idxs].mean(0)
                eye_w = np.linalg.norm(lmk[idxs] - c, axis=1).max() * 2.0
                r = max(eye_w * 0.26, 3.0)
                iris = np.zeros((h, w), np.float32)
                cv2.circle(iris, (int(c[0]), int(c[1])), int(r), 1.0, -1)
                eyepoly = np.zeros((h, w), np.float32)
                cv2.fillConvexPoly(eyepoly, cv2.convexHull(lmk[idxs].astype(np.int32)), 1.0)
                mask = cv2.GaussianBlur(iris * eyepoly, (0, 0), max(1.0, r * 0.25)) * vband
                tint(mask, _hex_to_bgr(str(p.get("pupil_color", "#5a3b2a"))), pupil * 0.8, 0.85, 1.0)

    return cv2.cvtColor(np.clip(hsv, 0, 255).astype(np.uint8), cv2.COLOR_HSV2BGR)


# ---------------------------------------------------------------------------
# 主入口
# ---------------------------------------------------------------------------

PORTRAIT_KEYS = [
    "skin_hf",
    "skin_lf",
    "skin_neutral",
    "skin_moist",
    "skin_surface",
    "blemish",
    "spot",
    "acne",
    "dark_circle",
    "nasolabial",
    "whiten",
    "ruddy",
    "translucent",
    "skin_temp",
    "skin_tint",
    "gloss",
    "eye_bright",
    "face_slim",
]
ALL_FACE_KEYS = PORTRAIT_KEYS + RESHAPE_KEYS + MAKEUP_KEYS


def _skin_mask_from_landmarks(bgr: np.ndarray, faces: list) -> np.ndarray:
    """用人脸轮廓凸包 ∩ 肤色，得到比 Haar 椭圆更贴合的皮肤蒙版。"""
    h, w = bgr.shape[:2]
    region = np.zeros((h, w), np.float32)
    for face in faces:
        lmk = np.asarray(face["lmk"], np.float32)
        hull = cv2.convexHull(lmk[LMK_CONTOUR + LMK_NOSE].astype(np.int32))
        cv2.fillConvexPoly(region, hull, 1.0)
    region = cv2.GaussianBlur(region, (0, 0), max(2.0, min(w, h) / 110))
    ycrcb = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb)
    cr, cb = ycrcb[:, :, 1], ycrcb[:, :, 2]
    skin = ((cr > 133) & (cr < 182) & (cb > 84) & (cb < 136)).astype(np.float32)
    skin = cv2.GaussianBlur(skin, (0, 0), max(2.0, min(w, h) / 120))
    return np.clip(region * np.clip(skin * 1.5, 0, 1), 0, 1)


def render(bgr: np.ndarray, params: dict, faces: list | None = None) -> np.ndarray:
    """对 BGR 图按参数渲染。faces=InsightFace 106点检测结果时启用精细重塑+妆容；
    否则回退到 Haar 近似。顺序：重塑 → 妆容 → 磨皮/肤色 → 滤镜 → 基础调色 → 曲线 → HSL → 清晰度。"""
    params = params or {}
    out = bgr
    use_lmk = bool(faces) and _has_any(params, ALL_FACE_KEYS)

    if use_lmk:
        out = landmark_reshape(out, faces, params)
        # 形变后关键点位置变化，但幅度小；妆容/磨皮用原检测足够稳。
        if _has_any(params, PORTRAIT_KEYS):
            mask = _skin_mask_from_landmarks(out, faces)
            out = apply_skin(out, params, mask)
            out = apply_eye_bright(
                out,
                params,
                [
                    tuple(
                        int(v)
                        for v in (
                            f["bbox"][0],
                            f["bbox"][1],
                            f["bbox"][2] - f["bbox"][0],
                            f["bbox"][3] - f["bbox"][1],
                        )
                    )
                    for f in faces
                ],
            )
        out = apply_makeup(out, faces, params)
    elif _has_any(params, PORTRAIT_KEYS):
        # 无关键点：Haar 近似
        hfaces = detect_faces(out)
        mask = skin_mask(out, hfaces)
        out = apply_face_slim(out, params, hfaces)
        out = apply_skin(out, params, mask)
        out = apply_eye_bright(out, params, hfaces)

    out = apply_filter(out, params)
    out = apply_basic(out, params)
    out = apply_curve(out, params)
    out = apply_hsl(out, params)
    out = apply_clarity(out, params)
    out = apply_detail_and_optics(out, params)
    return out
