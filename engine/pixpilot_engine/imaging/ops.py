"""高层图像算子（imaging）：影调 / 高斯模糊 / 锐化 / 缩放。

统一入口：C++ 引擎(native)可用时走 native 加速，否则回退 PIL。
回退实现与原 sidecar 的 PIL 调用逐一对应，保证未编译 C++ 时输出完全一致。
"""

from __future__ import annotations

from PIL import Image, ImageEnhance, ImageFilter

from . import native


def adjust_tone(
    img: Image.Image, brightness: float = 1.0, saturation: float = 1.0, contrast: float = 1.0
) -> Image.Image:
    if native.HAS_NATIVE:
        return native.adjust_tone(img, brightness, saturation, contrast)
    out = ImageEnhance.Brightness(img).enhance(brightness)
    out = ImageEnhance.Color(out).enhance(saturation)
    out = ImageEnhance.Contrast(out).enhance(contrast)
    return out


def gaussian_blur(img: Image.Image, radius: float) -> Image.Image:
    if native.HAS_NATIVE and radius > 0:
        return native.gaussian_blur(img, radius)
    return img.filter(ImageFilter.GaussianBlur(radius))


def sharpen(img: Image.Image, amount: float) -> Image.Image:
    if native.HAS_NATIVE:
        return native.sharpen(img, amount)
    return ImageEnhance.Sharpness(img).enhance(amount)


def resize(img: Image.Image, width: int, height: int) -> Image.Image:
    if native.HAS_NATIVE:
        return native.resize(img, width, height)
    return img.resize((width, height), Image.Resampling.BILINEAR)
