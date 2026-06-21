"""相机预设解析：标准 LUT 真实解析 + 二进制尽力解析 + 应用形状与效果。"""

from __future__ import annotations

import struct

import cv2
import numpy as np

from pixpilot_engine.imaging import preset_profiles as pp


def _write(tmp_path, name: str, data: bytes):
    p = tmp_path / name
    p.write_bytes(data)
    return str(p)


def _ncp(tags: dict[int, bytes]) -> bytes:
    """构造尼康 NCP "0310" TLV：NCP\\0 + [uint32 BE tag][uint32 BE len][value]。"""
    out = b"NCP\x00"
    for tag, val in tags.items():
        out += struct.pack(">I", tag) + struct.pack(">I", len(val)) + val
    return out


def test_parse_nikon_ncp_exact_params(tmp_path):
    # 复刻 "VitalityFilm Pmango" 的真实编码：tag = 逻辑序号×0x100，值=byte0-128，0xff=Auto。
    cm = bytes(
        [
            0x78, 0x88, 0x7A, 0x85, 0x89, 0x82, 0x73, 0x6A,  # 前两带
            0x77, 0xD5, 0x54, 0x4B, 0xB1, 0xA5, 0x6B, 0x62,
            0xAB, 0x59, 0x7C, 0x8E, 0x80, 0x87, 0x8F, 0x75,
            0x01, 0x01, 0x01, 0x00,
        ]
    )
    data = _ncp(
        {
            0x0100: b"0310",
            0x0200: b"VitalityFilm Pmango\x00",
            0x0400: b"\x00\x00",  # 自定义曲线 off
            0x0600: b"\x8e\x04",  # 锐化 3.50
            0x0700: b"\x7c\x04",  # 清晰度 -1.00
            0x1900: b"\x7c\x01",  # 对比度 -4
            0x1A00: b"\xb6\x01",  # 亮部 54
            0x1B00: b"\x6f\x01",  # 阴影 -17
            0x1C00: b"\x80\x01",  # 白电平 0
            0x1D00: b"\x7d\x01",  # 黑电平 -3
            0x1E00: b"\x80\x01",  # 饱和度 0
            0x1F00: cm,
        }
    )
    path = _write(tmp_path, "p.np3", data)
    prof = pp.load_profile(path, "np3")
    assert prof is not None and prof.nikon is not None and prof.source == "exact"
    pc = prof.nikon
    assert (pc.contrast, pc.highlights, pc.shadows, pc.white_level, pc.black_level, pc.saturation) == (
        -4.0, 54.0, -17.0, 0.0, -3.0, 0.0,
    )
    assert abs(pc.sharpening - 3.5) < 1e-6 and abs(pc.clarity + 1.0) < 1e-6
    assert pc.color_mixer is not None and pc.color_mixer.shape == (8, 3)
    assert pc.color_mixer[3, 0] == 85.0  # 0xd5-128
    # 渲染：必须可见地改变图像，且无错误
    img = (np.random.default_rng(7).random((40, 60, 3)) * 255).astype(np.uint8)
    out = pp.apply_profile(img, prof, 1.0)
    assert out.shape == img.shape
    assert float(np.abs(out.astype(int) - img.astype(int)).mean()) > 3.0
    assert np.array_equal(pp.apply_profile(img.copy(), prof, 0.0), img)


def test_nikon_overrides_dynamic_adjust_and_cache_safe(tmp_path):
    data = _ncp(
        {
            0x0100: b"0310",
            0x0200: b"t\x00",
            0x0600: b"\x8e\x04",  # 锐化 3.50
            0x1900: b"\x7c\x01",  # 对比度 -4
            0x1A00: b"\xb6\x01",  # 亮部 54
            0x1E00: b"\x80\x01",  # 饱和度 0
        }
    )
    path = _write(tmp_path, "t.np3", data)
    prof = pp.load_profile(path, "np3")
    assert prof.nikon.contrast == -4.0
    # 动态覆盖：返回副本，原解析（缓存）不被污染
    prof2 = pp.with_nikon_overrides(prof, {"nik_contrast": 80, "nik_saturation": 60})
    assert prof2.nikon.contrast == 80.0 and prof2.nikon.saturation == 60.0
    assert prof.nikon.contrast == -4.0  # 原对象未变
    assert pp.load_profile(path, "np3").nikon.contrast == -4.0  # 缓存未变
    # 越界覆盖被钳制到 [-100,100]
    prof3 = pp.with_nikon_overrides(prof, {"nik_contrast": 999})
    assert prof3.nikon.contrast == 100.0
    # 覆盖确实改变渲染
    img = (np.random.default_rng(2).random((40, 60, 3)) * 255).astype(np.uint8)
    a = pp.apply_profile(img, prof, 1.0)
    b = pp.apply_profile(img, prof2, 1.0)
    assert float(np.abs(a.astype(int) - b.astype(int)).mean()) > 2.0
    info = pp.describe_profile(path, "np3")
    assert info["parsed"] is True and info["source"] == "exact"
    assert info["values"]["contrast"] == -4.0
    assert info["values"]["highlights"] == 54.0
    assert info["values"]["sharpen"] == 3.5
    assert "尼康优化校准" in info["features"]


def test_global_adjust_modules_take_effect():
    """基本编辑二级模块：每项调整都应可见地改变渲染，且默认值视为无操作。"""
    import json

    from pixpilot_engine.imaging import editor_engine as ee
    from pixpilot_engine.imaging import native

    if not native.HAS_NATIVE:
        return  # 未编译 C++ 引擎时跳过
    bgr = (np.random.default_rng(0).random((96, 128, 3)) * 255).astype(np.uint8)
    base = {"look": "nikon-clear", "lut_intensity": 100}
    assert native.global_adjust_active(base) is False
    o0 = ee.apply_filter(bgr, base)
    cases = {
        "exposure": {"ga_exposure": 0.8},
        "wb_temp": {"ga_wb_temp": 7200},
        "wb_tint": {"ga_wb_tint": 8},
        "bright_color": {"ga_brightness": 20, "ga_contrast": 15, "ga_saturation": 25},
        "hi_sh": {"ga_highlights": 60, "ga_shadows": 50},
        "color_mixer": {"ga_color_mixer": json.dumps([[-30, 40, 0]] + [[0, 0, 0]] * 7)},
        "color_grading": {"ga_color_grading": json.dumps([[348, 40, -13], [0, 0, 0], [40, 30, 10]])},
    }
    for name, extra in cases.items():
        params = {**base, **extra}
        assert native.global_adjust_active(params) is True, name
        out = ee.apply_filter(bgr, params)
        d = float(np.abs(out.astype(int) - o0.astype(int)).mean())
        assert d > 0.5, f"{name} 无效果 d={d:.2f}"


def _gray(h=24, w=32, v=128):
    return np.full((h, w, 3), v, np.uint8)


def test_parse_cube_3d_identity_roundtrips(tmp_path):
    n = 2
    lines = ["TITLE \"id\"", f"LUT_3D_SIZE {n}"]
    for b in range(n):
        for g in range(n):
            for r in range(n):  # r 变化最快
                lines.append(f"{r/(n-1):.6f} {g/(n-1):.6f} {b/(n-1):.6f}")
    path = _write(tmp_path, "id.cube", ("\n".join(lines)).encode())
    prof = pp.load_profile(path, "cube")
    assert prof is not None and prof.lut3d is not None
    # 恒等 LUT：应用后与原图近似一致
    img = (np.random.default_rng(0).random((16, 16, 3)) * 255).astype(np.uint8)
    out = pp.apply_profile(img, prof, 1.0)
    assert out.shape == img.shape
    assert float(np.abs(out.astype(int) - img.astype(int)).mean()) < 6.0


def test_parse_cube_red_swap_changes_image(tmp_path):
    # 把红通道压暗的 2^3 LUT：应可见地改变红通道
    n = 2
    lines = [f"LUT_3D_SIZE {n}"]
    for b in range(n):
        for g in range(n):
            for r in range(n):
                lines.append(f"{(r/(n-1))*0.3:.6f} {g/(n-1):.6f} {b/(n-1):.6f}")
    path = _write(tmp_path, "redcut.cube", ("\n".join(lines)).encode())
    prof = pp.load_profile(path, "cube")
    img = _gray(v=255)
    out = pp.apply_profile(img, prof, 1.0)  # BGR：R 是通道 2
    assert out[..., 2].mean() < 150  # 红被压暗
    assert out[..., 0].mean() > 200  # 蓝基本不变


def test_parse_3dl(tmp_path):
    n = 2
    rows = ["0 1023"]  # mesh 行：N 个输入采样点（这里 N=2）
    for b in range(n):
        for g in range(n):
            for r in range(n):
                rows.append(f"{int(r*1023)} {int(g*1023)} {int(b*1023)}")
    path = _write(tmp_path, "x.3dl", ("\n".join(rows)).encode())
    prof = pp.load_profile(path, "3dl")
    assert prof is not None and prof.lut3d is not None


def test_binary_tone_curve_extracted(tmp_path):
    # 构造内嵌一段 256 字节 gamma 曲线的“尼康”二进制
    x = np.linspace(0, 1, 256)
    curve = np.clip(np.power(x, 0.6) * 255, 0, 255).astype(np.uint8)
    blob = b"NIKON\x00" + bytes(range(0, 60)) + curve.tobytes() + b"\x00\x10pad"
    path = _write(tmp_path, "f.ncp", blob)
    prof = pp.load_profile(path, "ncp")
    assert prof is not None
    assert prof.tone_curve is not None
    img = _gray(v=64)
    out = pp.apply_profile(img, prof, 1.0)
    assert out.mean() > 64  # gamma<1 提亮中间调


def test_unparseable_binary_returns_none_then_fallback(tmp_path):
    path = _write(tmp_path, "junk.pf2", struct.pack("<8f", *([0.0] * 8)))
    prof = pp.load_profile(path, "pf2")
    # 纯零数据无可提取信息 -> None；调用方据品牌回退
    fallback = pp.brand_fallback_profile("佳能")
    assert not fallback.is_empty()
    img = _gray(v=128)
    out = pp.apply_profile(img, fallback, 1.0)
    assert out.shape == img.shape
    assert prof is None or not prof.is_empty()


def test_brand_fallback_is_visible_and_distinct():
    # 品牌近似必须“看得见”：与原图差异显著，且各品牌彼此不同。
    img = (np.random.default_rng(5).random((48, 48, 3)) * 255).astype(np.uint8)
    outs = {b: pp.apply_profile(img.copy(), pp.brand_fallback_profile(b), 1.0) for b in ("尼康", "佳能", "索尼", "富士")}
    for b, out in outs.items():
        diff = float(np.abs(out.astype(int) - img.astype(int)).mean())
        assert diff > 8.0, f"{b} 效果过弱 diff={diff:.1f}"
    # 青橙(索尼) 与 暖调(佳能) 应明显不同
    assert float(np.abs(outs["索尼"].astype(int) - outs["佳能"].astype(int)).mean()) > 6.0


def test_named_look_applies_and_identity_at_zero():
    img = (np.random.default_rng(8).random((40, 40, 3)) * 255).astype(np.uint8)
    prof = pp.named_look_profile("fuji-velvia")
    assert prof is not None and prof.film is not None
    full = pp.apply_profile(img.copy(), prof, 1.0)
    assert float(np.abs(full.astype(int) - img.astype(int)).mean()) > 8.0
    assert np.array_equal(pp.apply_profile(img.copy(), prof, 0.0), img)
    assert pp.named_look_profile("不存在的名字") is None


def test_cube_size_keyword_not_misparsed(tmp_path):
    # 回归：LUT_3D_SIZE 中的 "3D" 不得被当作尺寸 3。用 size=4 的恒等 LUT 验证维度正确。
    n = 4
    lines = ["TITLE \"t\"", f"LUT_3D_SIZE {n}"]
    for b in range(n):
        for g in range(n):
            for r in range(n):
                lines.append(f"{r/(n-1):.5f} {g/(n-1):.5f} {b/(n-1):.5f}")
    path = _write(tmp_path, "s.cube", "\n".join(lines).encode())
    prof = pp.load_profile(path, "cube")
    assert prof is not None and prof.lut3d is not None
    assert prof.lut3d.shape == (n, n, n, 3)


def test_lut_fit_reproduces_known_transform(tmp_path):
    from pixpilot_engine.imaging import lut_fit

    rng = np.random.default_rng(1)
    src = (rng.random((200, 200, 3)) * 255).astype(np.uint8)
    # 已知全局变换：压红通道、提蓝通道（每像素一致，可被 3D LUT 完全捕获）
    f = src.astype(np.float32) / 255.0
    dst = np.clip(np.stack([f[..., 0] * 0.6, f[..., 1], np.sqrt(f[..., 2])], -1) * 255, 0, 255).astype(np.uint8)
    out_cube = str(tmp_path / "fit.cube")
    cube = lut_fit.fit_lut(src, dst, size=33)
    lut_fit.write_cube(cube, out_cube, "fit")
    prof = pp.load_profile(out_cube, "cube")
    applied = pp.apply_profile(cv2.cvtColor(src, cv2.COLOR_RGB2BGR), prof, 1.0)
    err = np.abs(cv2.cvtColor(applied, cv2.COLOR_BGR2RGB).astype(int) - dst.astype(int)).mean()
    assert err < 4.0, f"拟合 LUT 误差过大 {err:.2f}"


def test_sidecar_lut_takes_priority(tmp_path):

    # 一个“NP3”原文件 + 旁车 .cube：渲染应使用旁车精确 LUT。
    np3 = _write(tmp_path, "p.np3", b"NCP\x00" + bytes(40))
    n = 2
    lines = [f"LUT_3D_SIZE {n}"]
    for b in range(n):
        for g in range(n):
            for r in range(n):
                lines.append(f"{(r/(n-1))*0.2:.5f} {g/(n-1):.5f} {b/(n-1):.5f}")  # 强压红
    open(np3 + ".cube", "w").write("\n".join(lines))
    prof = pp.load_profile(np3, "np3")
    assert prof is not None and prof.lut3d is not None
    img = np.full((8, 8, 3), 255, np.uint8)  # 白：红应被压暗
    out = pp.apply_profile(img, prof, 1.0)
    assert out[..., 2].mean() < 120  # BGR 的红通道


def test_intensity_blend(tmp_path):
    prof = pp.brand_fallback_profile("索尼")
    img = (np.random.default_rng(3).random((20, 20, 3)) * 255).astype(np.uint8)
    full = pp.apply_profile(img, prof, 1.0)
    half = pp.apply_profile(img, prof, 0.5)
    zero = pp.apply_profile(img, prof, 0.0)
    assert np.array_equal(zero, img)
    # 半强度应介于原图与全强度之间
    d_full = np.abs(full.astype(int) - img.astype(int)).mean()
    d_half = np.abs(half.astype(int) - img.astype(int)).mean()
    assert d_half < d_full + 1e-6
