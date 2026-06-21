"""imaging：高层算子形状正确；C++ 引擎影调与 PIL 几乎一致（可用时）。"""

from __future__ import annotations

import numpy as np
import pytest
from PIL import Image, ImageEnhance

from pixpilot_engine.imaging import editor_engine, native, ops


def _img(h=40, w=50, seed=1):
    arr = (np.random.default_rng(seed).random((h, w, 3)) * 255).astype("uint8")
    return Image.fromarray(arr, "RGB")


def test_ops_shapes_and_mode():
    img = _img()
    assert ops.adjust_tone(img, 1.05, 1.03, 1.05).size == (50, 40)
    assert ops.gaussian_blur(img, 1.2).size == (50, 40)
    assert ops.sharpen(img, 1.3).size == (50, 40)
    out = ops.resize(img, 25, 20)
    assert out.size == (25, 20) and out.mode == "RGB"


def test_native_tone_parity_with_pil():
    if not native.HAS_NATIVE:
        pytest.skip("C++ 引擎未编译（HAS_NATIVE=False），跳过 parity")
    img = _img(64, 64, seed=7)
    b, s, c = 1.03, 1.05, 1.03
    pil = ImageEnhance.Brightness(img).enhance(b)
    pil = ImageEnhance.Color(pil).enhance(s)
    pil = ImageEnhance.Contrast(pil).enhance(c)
    cpp = native.adjust_tone(img, b, s, c)
    diff = np.abs(np.asarray(pil, int) - np.asarray(cpp, int))
    assert diff.max() <= 4, f"C++ 与 PIL 影调差异过大: {diff.max()}"


@pytest.mark.parametrize(
    "params",
    [
        {"denoise": 80},
        {"grain": 80},
        {"rotate": 5},
        {"vignette": 80},
        {"distortion": 0.12},
        {"clarity": -80},
        {"sharpen": -80},
        {"hue": 80},
    ],
)
def test_preset_inspector_adjustments_change_pixels(params):
    img = np.asarray(_img(64, 80, seed=19))[:, :, ::-1].copy()
    out = editor_engine.render(img, params)
    assert out.shape == img.shape and out.dtype == np.uint8
    assert float(np.abs(out.astype(int) - img.astype(int)).mean()) > 0.05
