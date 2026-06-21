"""相机内置滤镜 / 胶片模拟 / 创意风格配置文件的解析与应用（本地、纯算法）。

支持两类来源，统一解析为一个 Profile（可选 3D/1D LUT + 标量调整 + 色调曲线），
再在 OpenCV 引擎里真实应用到图像上：

  标准 3D/1D LUT 文本：.cube / .3dl / .csp / .lut / .look（含 ASC CDL）
  厂商私有二进制（尽力解析）：尼康 .ncp/.np2/.np3、佳能 .pf2/.pf3/.cff

私有二进制无公开格式文档，这里用启发式提取（内嵌 LUT 文本 → 256 级色调曲线 →
ASCII 参数标签近邻的有符号整数），任何解析失败都返回 None，调用方据品牌回退到
近似风格，保证“选中即生效”。不复用任何第三方应用的专有代码或权重。
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field

import cv2
import numpy as np

from . import native

# ---------------------------------------------------------------------------
# Profile 数据结构
# ---------------------------------------------------------------------------


@dataclass
class FilmLook:
    """胶片/创意风格的完整色彩设计（白平衡 + 影调 S 曲线 + 分离色调 + 通道 gamma + 饱和）。

    取值为归一化幅度，apply 时按强度作用，目标是“看得见且讨喜”的成片风格，
    用于：①无法解析的厂商私有配置文件的品牌近似；②内置命名风格的统一渲染。
    """

    wb: tuple = (1.0, 1.0, 1.0)  # 逐通道增益 (R,G,B)，白平衡
    exposure: float = 0.0  # 以 2^x 作用
    black_point: float = 0.0  # >0 压黑增通透，<0 提黑做哑光胶片
    contrast: float = 0.0  # S 曲线强度 [0,1]
    pivot: float = 0.45  # S 曲线中心
    channel_gamma: tuple = (1.0, 1.0, 1.0)  # 逐通道 gamma，整体色偏
    saturation: float = 0.0  # 全局饱和增量
    vibrance: float = 0.0  # 自然饱和（保护高饱和/肤色）
    shadow_tint: tuple = (0.0, 0.0, 0.0)  # 阴影染色 (R,G,B)
    highlight_tint: tuple = (0.0, 0.0, 0.0)  # 高光染色 (R,G,B)
    split: float = 0.0  # 分离色调强度


@dataclass
class NikonPC:
    """尼康优化校准（Picture Control）的真实参数，单位与 NX Studio 一致（多为 [-100,100]）。

    从 .NP3/.NCP（NCP "0310" TLV）精确解析得到，apply 时由 C++ 引擎按尼康模型复刻，
    而非任何近似 FilmLook。
    """

    contrast: float = 0.0  # 对比度
    highlights: float = 0.0  # 亮部
    shadows: float = 0.0  # 阴影
    white_level: float = 0.0  # 白电平
    black_level: float = 0.0  # 黑电平
    saturation: float = 0.0  # 饱和度
    color_mixer: np.ndarray | None = None  # (8,3) float，颜色混合器 8 色相带×(H,S,L)，[-100,100]
    tone_curve: np.ndarray | None = None  # (256,) float[0,1]，自定义色调曲线（启用时）
    sharpening: float = 0.0  # 锐化（记录用，色彩复刻不依赖）
    clarity: float = 0.0  # 清晰度（记录用）

    def is_active(self) -> bool:
        if self.color_mixer is not None and float(np.abs(self.color_mixer).max()) > 0.5:
            return True
        if self.tone_curve is not None:
            return True
        return any(
            abs(v) > 0.5
            for v in (
                self.contrast,
                self.highlights,
                self.shadows,
                self.white_level,
                self.black_level,
                self.saturation,
            )
        )


@dataclass
class Profile:
    """归一化后的调色配置。lut3d/film 优先；其余为可选的标量/曲线微调。"""

    lut3d: np.ndarray | None = None  # (N,N,N,3) float[0,1]，按 [r,g,b] 索引，RGB 输出
    lut1d: np.ndarray | None = None  # (256,) 或 (256,3) uint8，输入域曲线
    tone_curve: np.ndarray | None = None  # (256,) uint8，亮度域色调曲线
    contrast: float = 0.0  # [-100,100]
    brightness: float = 0.0  # [-100,100]
    saturation: float = 0.0  # [-100,100]
    hue: float = 0.0  # 度
    # ASC CDL（slope/offset/power 各 3 通道 RGB；sat 全局）
    cdl: tuple | None = None
    film: FilmLook | None = None  # 完整成片风格（品牌近似/内置风格）
    nikon: NikonPC | None = None  # 尼康优化校准真实参数（.NP3/.NCP 精确解析）
    source: str = "exact"  # exact | approximate
    notes: list[str] = field(default_factory=list)

    def is_empty(self) -> bool:
        return (
            self.lut3d is None
            and self.lut1d is None
            and self.tone_curve is None
            and self.cdl is None
            and self.film is None
            and (self.nikon is None or not self.nikon.is_active())
            and abs(self.contrast) < 0.01
            and abs(self.brightness) < 0.01
            and abs(self.saturation) < 0.01
            and abs(self.hue) < 0.01
        )


# ---------------------------------------------------------------------------
# 解析缓存（按 path + mtime）
# ---------------------------------------------------------------------------

_CACHE: dict[str, tuple[float, Profile | None]] = {}


def load_profile(path: str, fmt: str) -> Profile | None:
    """按文件路径解析为 Profile；解析失败或文件缺失返回 None。带 mtime 缓存。"""
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return None
    sidecar = path + ".cube"
    if os.path.isfile(sidecar):  # 旁车 LUT 也纳入缓存键，便于校准后立即生效
        try:
            mtime = max(mtime, os.path.getmtime(sidecar))
        except OSError:
            pass
    cached = _CACHE.get(path)
    if cached and cached[0] == mtime:
        return cached[1]
    profile = _parse(path, fmt)
    _CACHE[path] = (mtime, profile)
    return profile


def describe_profile(path: str, fmt: str) -> dict:
    """把预设解析结果转换为右侧检视面板可消费的稳定结构。"""
    prof = load_profile(path, fmt)
    if prof is None:
        return {
            "parsed": False,
            "source": "approximate",
            "notes": ["文件参数不可解析，将使用品牌近似效果"],
            "values": {},
            "features": [],
        }
    values = {
        "contrast": float(prof.contrast),
        "brightness": float(prof.brightness),
        "saturation": float(prof.saturation),
        "hue": float(prof.hue),
    }
    features: list[str] = []
    if prof.lut3d is not None:
        features.append(f"{prof.lut3d.shape[0]}³ 3D LUT")
    if prof.lut1d is not None:
        features.append("1D LUT")
    if prof.tone_curve is not None:
        features.append("色调曲线")
    if prof.cdl is not None:
        features.append("ASC CDL")
    if prof.film is not None:
        features.append("成片风格")
    if prof.nikon is not None:
        pc = prof.nikon
        values.update(
            {
                "contrast": float(pc.contrast),
                "highlights": float(pc.highlights),
                "shadows": float(pc.shadows),
                "whites": float(pc.white_level),
                "blacks": float(pc.black_level),
                "saturation": float(pc.saturation),
                "sharpen": float(pc.sharpening),
                "clarity": float(pc.clarity),
            }
        )
        features.append("尼康优化校准")
        if pc.color_mixer is not None:
            features.append("8 色颜色混合器")
        if pc.tone_curve is not None:
            features.append("自定义色调曲线")
    return {
        "parsed": not prof.is_empty(),
        "source": prof.source,
        "notes": list(prof.notes),
        "values": values,
        "features": features,
    }


# UI 动态调整：覆盖键 → NikonPC 字段（取值均为 NX Studio 单位 [-100,100]）。
_NIKON_OVERRIDE_KEYS = {
    "nik_contrast": "contrast",
    "nik_highlights": "highlights",
    "nik_shadows": "shadows",
    "nik_white": "white_level",
    "nik_black": "black_level",
    "nik_saturation": "saturation",
}


def with_nikon_overrides(prof: Profile, params: dict) -> Profile:
    """把右侧栏动态调整（nik_* 绝对值）覆盖到尼康优化校准参数上。

    返回**副本**（不改动 load_profile 的解析缓存）；无尼康参数或无覆盖键时原样返回。
    """
    import dataclasses

    if prof is None or prof.nikon is None:
        return prof
    present = {k: v for k, v in _NIKON_OVERRIDE_KEYS.items() if k in params}
    if not present:
        return prof
    pc = dataclasses.replace(prof.nikon)  # 浅拷贝（color_mixer/tone_curve 只读共享）
    for key, attr in present.items():
        try:
            val = float(params[key])
        except (TypeError, ValueError):
            continue
        setattr(pc, attr, max(-100.0, min(100.0, val)))
    return dataclasses.replace(prof, nikon=pc)


def _parse(path: str, fmt: str) -> Profile | None:
    # 最高优先：若存在「参考图实测导出」的同名 .cube 旁车文件，则逐像素级精确重放该预设。
    sidecar = path + ".cube"
    if os.path.isfile(sidecar):
        prof = _parse(sidecar, "cube")
        if prof is not None and not prof.is_empty():
            prof.notes.append("参考实测 LUT")
            return prof
    try:
        with open(path, "rb") as fh:
            data = fh.read()
    except OSError:
        return None
    if not data:
        return None
    fmt = (fmt or "").lower()
    try:
        if fmt in ("cube", "3dl", "lut", "csp", "look"):
            return _parse_text_lut(data, fmt)
        if fmt in ("ncp", "np2", "np3"):
            return _parse_binary(data, vendor="nikon")
        if fmt in ("pf2", "pf3", "cff"):
            return _parse_binary(data, vendor="canon")
    except Exception:
        return None
    return None


# ---------------------------------------------------------------------------
# 标准 LUT 文本解析
# ---------------------------------------------------------------------------

_NUM = re.compile(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?")


def _parse_text_lut(data: bytes, fmt: str) -> Profile | None:
    text = data.decode("latin-1", errors="ignore")
    if fmt == "csp" or "CSPLUTV" in text:
        prof = _parse_csp(text)
        if prof:
            return prof
    if fmt == "3dl":
        prof = _parse_3dl(text)
        if prof:
            return prof
    # .cube / .lut / .look 优先按 Adobe cube 解析；.look 再尝试 ASC CDL
    prof = _parse_cube(text)
    if prof:
        return prof
    if fmt in ("look", "lut"):
        prof = _parse_cdl(text)
        if prof:
            return prof
    if fmt == "lut":  # 兜底：当作 3dl 整数表
        return _parse_3dl(text)
    return None


def _floats(line: str) -> list[float]:
    return [float(x) for x in _NUM.findall(line)]


def _parse_cube(text: str) -> Profile | None:
    size3d: int | None = None
    size1d: int | None = None
    dmin = [0.0, 0.0, 0.0]
    dmax = [1.0, 1.0, 1.0]
    rows: list[list[float]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        upper = line.upper()
        if upper.startswith("TITLE"):
            continue
        if upper.startswith("LUT_3D_SIZE"):
            parts = line.split()  # 取关键字后的数值，避免把 "3D" 里的 3 误读为尺寸
            size3d = int(float(parts[-1])) if len(parts) >= 2 else None
            continue
        if upper.startswith("LUT_1D_SIZE"):
            parts = line.split()
            size1d = int(float(parts[-1])) if len(parts) >= 2 else None
            continue
        if upper.startswith("DOMAIN_MIN"):
            dmin = (_floats(line) + dmin)[:3]
            continue
        if upper.startswith("DOMAIN_MAX"):
            dmax = (_floats(line) + dmax)[:3]
            continue
        if upper.startswith(("LUT_3D_INPUT_RANGE", "LUT_1D_INPUT_RANGE")):
            continue
        vals = _floats(line)
        if len(vals) >= 3:
            rows.append(vals[:3])
    if not rows:
        return None
    arr = np.asarray(rows, dtype=np.float32)
    if size3d and arr.shape[0] >= size3d**3:
        n = size3d
        cube = arr[: n**3].reshape(n, n, n, 3)  # 顺序 [b,g,r]，r 变化最快
        lut3d = np.ascontiguousarray(np.transpose(cube, (2, 1, 0, 3)))  # -> [r,g,b]
        return Profile(lut3d=np.clip(lut3d, 0.0, 1.0), source="exact", notes=["3D LUT"])
    if size1d and arr.shape[0] >= size1d:
        lut1d = _resample_1d(arr[:size1d], dmin, dmax)
        return Profile(lut1d=lut1d, source="exact", notes=["1D LUT"])
    # 无显式尺寸：若总数是立方数则当 3D
    n = round(round(arr.shape[0]) ** (1 / 3))
    if n >= 2 and n**3 == arr.shape[0]:
        cube = arr.reshape(n, n, n, 3)
        lut3d = np.ascontiguousarray(np.transpose(cube, (2, 1, 0, 3)))
        return Profile(lut3d=np.clip(lut3d, 0.0, 1.0), source="exact", notes=["3D LUT"])
    return None


def _parse_3dl(text: str) -> Profile | None:
    rows: list[list[int]] = []
    mesh: list[int] | None = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        nums = _NUM.findall(line)
        if not nums:
            continue
        ints = [int(float(x)) for x in nums]
        if len(ints) >= 3:
            rows.append(ints[:3])
        elif mesh is None and len(ints) >= 2:
            mesh = ints  # 首行常是 mesh（输入采样点），仅用于推断尺寸
    if len(rows) < 8:
        return None
    arr = np.asarray(rows, dtype=np.float32)
    n = round(round(arr.shape[0]) ** (1 / 3))
    if n < 2 or n**3 != arr.shape[0]:
        return None
    maxv = float(arr.max())
    depth = 1023.0 if maxv <= 1023 else (4095.0 if maxv <= 4095 else 65535.0)
    arr = np.clip(arr / depth, 0.0, 1.0)
    cube = arr.reshape(n, n, n, 3)  # 3dl 同样 b 慢 r 快
    lut3d = np.ascontiguousarray(np.transpose(cube, (2, 1, 0, 3)))
    return Profile(lut3d=lut3d, source="exact", notes=["3D LUT (3dl)"])


def _parse_csp(text: str) -> Profile | None:
    """cineSpace .csp：头部 CSPLUTV100 + 1D/3D + 元数据 + 轴定义 + 数据。"""
    tokens = text.split()
    if not tokens or not tokens[0].upper().startswith("CSPLUTV"):
        # 也可能 fmt=csp 但实为 cube
        return None
    kind = ""
    for tok in tokens[1:4]:
        if tok.upper() in ("1D", "3D"):
            kind = tok.upper()
            break
    if kind != "3D":
        return None
    nums = [float(x) for x in _NUM.findall(text)]
    # 跳过头部版本号；找到三个轴尺寸
    # 简化：从所有整数里找连续的三个相等小整数作为维度
    ints = [int(n) for n in nums if abs(n - round(n)) < 1e-6 and 1 < n < 257]
    n = None
    for cand in ints[:30]:
        if cand**3 * 3 <= len(nums):
            n = cand
            break
    if not n:
        return None
    triples = np.asarray(nums[-(n**3 * 3):], dtype=np.float32).reshape(-1, 3)
    if triples.shape[0] < n**3:
        return None
    triples = triples[: n**3]
    if float(triples.max()) > 1.5:  # 可能是 0..255 或 0..65535
        triples = triples / float(triples.max())
    cube = triples.reshape(n, n, n, 3)
    lut3d = np.ascontiguousarray(np.transpose(cube, (2, 1, 0, 3)))
    return Profile(lut3d=np.clip(lut3d, 0.0, 1.0), source="exact", notes=["3D LUT (csp)"])


def _parse_cdl(text: str) -> Profile | None:
    """ASC CDL：Slope/Offset/Power (各 RGB) + Saturation。常见于 .look/.cdl/.ccc。"""

    def grab(tag: str) -> list[float] | None:
        m = re.search(rf"<{tag}>\s*([^<]+)</{tag}>", text, re.IGNORECASE)
        if not m:
            return None
        vals = _floats(m.group(1))
        return vals[:3] if len(vals) >= 3 else None

    slope = grab("Slope")
    offset = grab("Offset")
    power = grab("Power")
    sat_m = re.search(r"<Saturation>\s*([^<]+)</Saturation>", text, re.IGNORECASE)
    sat = float(_floats(sat_m.group(1))[0]) if sat_m and _floats(sat_m.group(1)) else 1.0
    if not (slope or offset or power):
        return None
    cdl = (
        slope or [1.0, 1.0, 1.0],
        offset or [0.0, 0.0, 0.0],
        power or [1.0, 1.0, 1.0],
        sat,
    )
    return Profile(cdl=cdl, source="exact", notes=["ASC CDL"])


def _resample_1d(arr: np.ndarray, dmin, dmax) -> np.ndarray:
    """把任意长度的 1D LUT（每行 RGB）重采样为 256×3 uint8 输入域曲线。"""
    n = arr.shape[0]
    xs = np.linspace(0.0, 1.0, n)
    out = np.zeros((256, 3), np.uint8)
    grid = np.linspace(0.0, 1.0, 256)
    for c in range(3):
        ys = np.clip((arr[:, c] - dmin[c]) / max(1e-6, dmax[c] - dmin[c]), 0.0, 1.0)
        out[:, c] = np.clip(np.interp(grid, xs, ys) * 255.0, 0, 255).astype(np.uint8)
    return out


# ---------------------------------------------------------------------------
# 厂商私有二进制：尽力解析
# ---------------------------------------------------------------------------

_LABELS = {
    "contrast": "contrast",
    "brightness": "brightness",
    "saturation": "saturation",
    "hue": "hue",
}


def _parse_ncp(data: bytes) -> Profile | None:
    """解析尼康 .NP3/.NCP（NCP "0310" TLV）为精确的优化校准参数。

    记录格式：`NCP\\0` + 重复 [uint32 BE tag][uint32 BE len][value]。
    tag→参数映射见 nikon-np3-format 记录；数值字节 0xff 表示 Auto/未设(按 0 处理)。
    """
    if data[:4] != b"NCP\x00":
        return None
    tags: dict[int, bytes] = {}
    i = 4
    n = len(data)
    while i + 8 <= n:
        tag = int.from_bytes(data[i : i + 4], "big")
        ln = int.from_bytes(data[i + 4 : i + 8], "big")
        i += 8
        if ln < 0 or i + ln > n:
            break
        tags[tag] = data[i : i + ln]
        i += ln
    if not tags:
        return None

    def sval(tag: int) -> float:
        """signed 调整值：value[0]-128。

        NX Studio 各滑块有效范围在 [-100,100]；越界字节（0xff=Auto、0x00、0x01
        等占位/哨兵）一律视为「未设」返回 0，避免把占位当成 ±127 破坏画面。
        """
        v = tags.get(tag)
        if not v:
            return 0.0
        val = v[0] - 128
        return float(val) if -100 <= val <= 100 else 0.0

    # 注：实际 tag 编码为「逻辑序号 × 0x100」（uint32 BE 第 3 字节承载序号）。
    pc = NikonPC(
        contrast=sval(0x1900),
        highlights=sval(0x1A00),
        shadows=sval(0x1B00),
        white_level=sval(0x1C00),
        black_level=sval(0x1D00),
        saturation=sval(0x1E00),
        sharpening=sval(0x0600) * 0.25,
        clarity=sval(0x0700) * 0.25,
    )
    # 颜色混合器：tag 0x1f00 前 24 字节 = 8 色相带×(H,S,L)，每字节 -128
    cmv = tags.get(0x1F00)
    if cmv and len(cmv) >= 24:
        vals = [cmv[j] - 128 for j in range(24)]
        vals = [v if -100 <= v <= 100 else 0 for v in vals]  # 越界=哨兵→0
        cm = np.array(vals, dtype=np.float32).reshape(8, 3)
        if float(np.abs(cm).max()) > 0.5:
            pc.color_mixer = cm
    # 自定义色调曲线：tag 0x0400 标志启用时，查找 256 级曲线表
    curve_flag = tags.get(0x0400)
    if curve_flag and curve_flag[0] not in (0x00, 0xFF):
        c = _scan_tone_curve(data)
        if c is not None:
            pc.tone_curve = c.astype(np.float32) / 255.0
    if not pc.is_active():
        return None
    return Profile(source="exact", notes=["尼康优化校准"], nikon=pc)


def _parse_binary(data: bytes, vendor: str) -> Profile | None:
    notes: list[str] = []
    # 0) 尼康 NCP/NP TLV（最精确）：直接解析真实优化校准参数
    if vendor == "nikon":
        prof = _parse_ncp(data)
        if prof is not None:
            return prof
    # 1) 内嵌 LUT 文本（部分 .look/.csp 改名或封装）
    ascii_blob = data.decode("latin-1", errors="ignore")
    if "LUT_3D_SIZE" in ascii_blob or "LUT_1D_SIZE" in ascii_blob or "CSPLUTV" in ascii_blob:
        start = min(
            (ascii_blob.find(k) for k in ("LUT_3D_SIZE", "LUT_1D_SIZE", "CSPLUTV") if ascii_blob.find(k) >= 0),
            default=-1,
        )
        if start >= 0:
            prof = _parse_text_lut(ascii_blob[start:].encode("latin-1"), "lut")
            if prof:
                prof.notes.append(f"{vendor} 内嵌 LUT")
                return prof

    profile = Profile(source="approximate")

    # 2) 提取 256 级单调色调曲线（厂商配置常内嵌输出曲线表）
    curve = _scan_tone_curve(data)
    if curve is not None:
        profile.tone_curve = curve
        profile.source = "exact"
        notes.append("内嵌色调曲线")

    # 3) ASCII 参数标签近邻的有符号小整数（尼康 -3..+3 体系等）
    found = _scan_labeled_params(ascii_blob)
    for key, val in found.items():
        setattr(profile, key, val)
    if found:
        profile.source = "exact" if profile.source == "exact" else "exact"
        notes.append("标签参数")

    profile.notes = notes
    if profile.is_empty():
        return None
    return profile


def _scan_tone_curve(data: bytes) -> np.ndarray | None:
    """在二进制里查找一段单调非降、覆盖足够动态范围、长度为 256 的字节表当作色调曲线。"""
    arr = np.frombuffer(data, dtype=np.uint8)
    n = arr.shape[0]
    if n < 256:
        return None
    best: np.ndarray | None = None
    # 曲线表通常靠近文件头部；逐字节扫描但限制区域，兼顾命中率与开销。
    limit = min(n - 256, 1 << 20)
    for off in range(0, limit + 1):
        window = arr[off : off + 256].astype(np.int16)
        diffs = np.diff(window)
        if np.any(diffs < 0):
            continue
        if window[0] > 40 or window[-1] < 215:
            continue
        if int(window[-1]) - int(window[0]) < 180:
            continue
        # 排除近似严格线性（无调色意义）
        ideal = np.linspace(window[0], window[-1], 256)
        if float(np.abs(window - ideal).mean()) < 1.5:
            continue
        best = window.astype(np.uint8)
        break
    return best


def _scan_labeled_params(blob: str) -> dict[str, float]:
    out: dict[str, float] = {}
    low = blob.lower()
    for label, key in _LABELS.items():
        idx = low.find(label)
        if idx < 0:
            continue
        tail = blob[idx + len(label) : idx + len(label) + 24]
        nums = re.findall(r"[-+]?\d+", tail)
        if not nums:
            continue
        raw = int(nums[0])
        if -3 <= raw <= 3:  # 尼康/佳能多为 -3..+3 档
            out[key] = float(raw) * 30.0
        elif -100 <= raw <= 100:
            out[key] = float(raw)
    return out


# ---------------------------------------------------------------------------
# 应用：把 Profile 真实作用到图像（BGR uint8），按 intensity 混合
# ---------------------------------------------------------------------------


def _apply_lut3d(rgb: np.ndarray, lut: np.ndarray) -> np.ndarray:
    """三线性插值应用 3D LUT。rgb: HxWx3 float[0,1]；lut: [r,g,b] 索引。"""
    n = lut.shape[0]
    coord = np.clip(rgb, 0.0, 1.0) * (n - 1)
    i0 = np.clip(np.floor(coord).astype(np.int32), 0, n - 2)
    frac = (coord - i0).astype(np.float32)
    r0, g0, b0 = i0[..., 0], i0[..., 1], i0[..., 2]
    fr, fg, fb = frac[..., 0:1], frac[..., 1:2], frac[..., 2:3]

    def corner(dr: int, dg: int, db: int) -> np.ndarray:
        return lut[r0 + dr, g0 + dg, b0 + db]

    c00 = corner(0, 0, 0) * (1 - fr) + corner(1, 0, 0) * fr
    c10 = corner(0, 1, 0) * (1 - fr) + corner(1, 1, 0) * fr
    c01 = corner(0, 0, 1) * (1 - fr) + corner(1, 0, 1) * fr
    c11 = corner(0, 1, 1) * (1 - fr) + corner(1, 1, 1) * fr
    c0 = c00 * (1 - fg) + c10 * fg
    c1 = c01 * (1 - fg) + c11 * fg
    return c0 * (1 - fb) + c1 * fb


def _apply_cdl(rgb: np.ndarray, cdl: tuple) -> np.ndarray:
    slope, offset, power, sat = cdl
    slope = np.asarray(slope, np.float32)
    offset = np.asarray(offset, np.float32)
    power = np.asarray(power, np.float32)
    out = np.clip(rgb * slope + offset, 0.0, 1.0) ** np.clip(power, 1e-3, None)
    if abs(sat - 1.0) > 1e-3:
        luma = (out * np.array([0.2126, 0.7152, 0.0722], np.float32)).sum(axis=2, keepdims=True)
        out = np.clip(luma + (out - luma) * sat, 0.0, 1.0)
    return np.clip(out, 0.0, 1.0)


def _apply_scalars(rgb: np.ndarray, prof: Profile) -> np.ndarray:
    out = rgb
    if abs(prof.brightness) > 0.01:
        out = np.clip(out + prof.brightness / 100.0 * 0.4, 0.0, 1.0)
    if abs(prof.contrast) > 0.01:
        f = 1.0 + prof.contrast / 100.0 * 0.6
        out = np.clip((out - 0.5) * f + 0.5, 0.0, 1.0)
    if abs(prof.saturation) > 0.01 or abs(prof.hue) > 0.01:
        # 在 float HSV 上处理，避免 uint8 往返量化导致的色阶断裂与色相漂移。
        hsv = cv2.cvtColor(np.clip(out, 0.0, 1.0).astype(np.float32), cv2.COLOR_RGB2HSV)
        if abs(prof.saturation) > 0.01:
            hsv[:, :, 1] = np.clip(hsv[:, :, 1] * (1.0 + prof.saturation / 100.0), 0.0, 1.0)
        if abs(prof.hue) > 0.01:
            hsv[:, :, 0] = (hsv[:, :, 0] + prof.hue) % 360.0  # float HSV 的 H 为 0..360
        out = np.clip(cv2.cvtColor(hsv, cv2.COLOR_HSV2RGB), 0.0, 1.0)
    return out


def _apply_film_look(rgb: np.ndarray, look: FilmLook) -> np.ndarray:
    """在 float RGB[0,1] 上应用完整成片风格。

    渲染**必须**经 C++ 图像引擎完成（线性光下做曝光/白平衡，再依次通道
    gamma → 黑场 → S 曲线 → 分离色调 → 饱和/自然饱和，单程、无 uint8 量化，
    与 Photoshop / Camera Raw 一致）。C++ 引擎不可用时直接报错，不再回退到
    任何 Python 近似算法。
    """
    if not native.HAS_NATIVE:
        raise RuntimeError(
            "C++ 图像引擎 pixpilot_image_engine 未编译/加载，无法进行成片风格渲染；"
            "请先构建 native/image_engine（pip install --no-build-isolation .）。"
        )
    return np.clip(native.apply_film_look(rgb, look), 0.0, 1.0)


def apply_profile(bgr: np.ndarray, prof: Profile, intensity: float) -> np.ndarray:
    """把 Profile 应用到 BGR uint8 图像；intensity ∈ [0,1] 与原图混合。"""
    if prof is None or prof.is_empty() or intensity <= 0:
        return bgr
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    if prof.tone_curve is not None:
        graded8 = cv2.LUT(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), prof.tone_curve)
        rgb = graded8.astype(np.float32) / 255.0
    if prof.lut1d is not None:
        src8 = (np.clip(rgb, 0, 1) * 255).astype(np.uint8)
        if prof.lut1d.ndim == 2 and prof.lut1d.shape[1] == 3:
            for c in range(3):
                src8[:, :, c] = cv2.LUT(src8[:, :, c], prof.lut1d[:, c])
        else:
            src8 = cv2.LUT(src8, prof.lut1d)
        rgb = src8.astype(np.float32) / 255.0
    if prof.lut3d is not None:
        rgb = _apply_lut3d(rgb, prof.lut3d)
    if prof.cdl is not None:
        rgb = _apply_cdl(rgb, prof.cdl)
    rgb = _apply_scalars(rgb, prof)
    if prof.nikon is not None and prof.nikon.is_active():
        if not native.HAS_NATIVE:
            raise RuntimeError(
                "C++ 图像引擎 pixpilot_image_engine 未编译/加载，无法渲染尼康优化校准；"
                "请先构建 native/image_engine（pip install --no-build-isolation .）。"
            )
        rgb = np.clip(native.apply_picture_control(rgb, prof.nikon), 0.0, 1.0)
    if prof.film is not None:
        rgb = _apply_film_look(rgb, prof.film)
    graded = cv2.cvtColor((np.clip(rgb, 0, 1) * 255).astype(np.uint8), cv2.COLOR_RGB2BGR)
    if intensity >= 1.0:
        return graded
    return cv2.addWeighted(graded, intensity, bgr, 1.0 - intensity, 0)


# ---------------------------------------------------------------------------
# 解析失败时的品牌成片风格（保证“选中即生效”且讨喜）
# 私有二进制无法解析时，按品牌签名风格做强而有特征的近似成片。
# ---------------------------------------------------------------------------

_BRAND_LOOK: dict[str, FilmLook] = {
    # 尼康：鲜明通透、干净有力，阴影微冷
    "尼康": FilmLook(
        wb=(1.02, 1.0, 1.0),
        black_point=0.05,
        contrast=0.5,
        saturation=0.18,
        vibrance=0.14,
        split=0.10,
        shadow_tint=(-0.1, 0.0, 0.25),
        highlight_tint=(0.05, 0.02, -0.05),
    ),
    # 佳能：温暖讨喜肤色、高光柔和
    "佳能": FilmLook(
        wb=(1.06, 1.0, 0.94),
        black_point=0.02,
        contrast=0.32,
        pivot=0.5,
        saturation=0.06,
        vibrance=0.18,
        split=0.16,
        shadow_tint=(0.12, 0.04, -0.06),
        highlight_tint=(0.18, 0.10, -0.10),
    ),
    # 索尼：青橙电影、饱满现代
    "索尼": FilmLook(
        wb=(1.0, 1.0, 1.02),
        black_point=0.06,
        contrast=0.5,
        saturation=0.20,
        vibrance=0.10,
        split=0.5,
        shadow_tint=(-0.25, 0.10, 0.30),
        highlight_tint=(0.30, 0.12, -0.18),
    ),
    # 富士 Classic Chrome：克制低饱、影调扎实、琥珀高光
    "富士": FilmLook(
        wb=(1.0, 1.01, 0.99),
        channel_gamma=(1.0, 0.97, 1.04),
        black_point=0.06,
        contrast=0.46,
        saturation=-0.16,
        vibrance=0.06,
        split=0.22,
        shadow_tint=(-0.05, 0.05, 0.10),
        highlight_tint=(0.20, 0.12, -0.12),
    ),
    "未分类": FilmLook(
        black_point=0.04,
        contrast=0.34,
        saturation=0.10,
        vibrance=0.12,
    ),
}


def brand_fallback_profile(brand: str) -> Profile:
    look = _BRAND_LOOK.get(brand, _BRAND_LOOK["未分类"])
    return Profile(source="approximate", notes=["品牌近似"], film=look)


# ---------------------------------------------------------------------------
# 内置命名风格（与前端 16 个预设一一对应），统一走成片风格引擎，保证讨喜。
# ---------------------------------------------------------------------------

_NAMED_LOOKS: dict[str, FilmLook] = {
    # 尼康
    "nikon-clear": FilmLook(wb=(1.02, 1.0, 1.0), black_point=0.05, contrast=0.5, saturation=0.18, vibrance=0.14, split=0.10, shadow_tint=(-0.1, 0.0, 0.25), highlight_tint=(0.05, 0.02, -0.05)),
    "nikon-portrait": FilmLook(wb=(1.04, 1.0, 0.98), contrast=0.24, pivot=0.52, saturation=0.02, vibrance=0.16, split=0.12, shadow_tint=(0.06, 0.02, 0.0), highlight_tint=(0.12, 0.07, -0.06)),
    "nikon-flat": FilmLook(black_point=-0.06, contrast=0.0, saturation=-0.18, vibrance=0.04),
    "nikon-landscape": FilmLook(wb=(1.0, 1.01, 1.01), black_point=0.07, contrast=0.55, saturation=0.24, vibrance=0.12, split=0.16, shadow_tint=(-0.1, 0.08, 0.2), highlight_tint=(0.08, 0.06, -0.04)),
    # 佳能
    "canon-faithful": FilmLook(black_point=0.02, contrast=0.22, saturation=0.04, vibrance=0.08),
    "canon-portrait": FilmLook(wb=(1.06, 1.0, 0.94), black_point=0.02, contrast=0.32, pivot=0.5, saturation=0.06, vibrance=0.18, split=0.16, shadow_tint=(0.12, 0.04, -0.06), highlight_tint=(0.18, 0.1, -0.1)),
    "canon-fine": FilmLook(black_point=0.05, contrast=0.34, saturation=0.1, vibrance=0.12, split=0.08, highlight_tint=(0.06, 0.05, 0.0)),
    "canon-cinema": FilmLook(wb=(1.04, 1.0, 0.98), black_point=0.06, contrast=0.46, saturation=0.06, vibrance=0.08, split=0.42, shadow_tint=(-0.18, 0.06, 0.22), highlight_tint=(0.28, 0.14, -0.16)),
    # 索尼
    "sony-vivid": FilmLook(black_point=0.06, contrast=0.5, saturation=0.28, vibrance=0.1, split=0.1, highlight_tint=(0.06, 0.04, -0.04)),
    "sony-portrait": FilmLook(wb=(1.03, 1.0, 0.99), contrast=0.26, pivot=0.52, saturation=0.04, vibrance=0.18, split=0.1, highlight_tint=(0.1, 0.07, -0.04)),
    "sony-teal": FilmLook(wb=(1.0, 1.0, 1.02), black_point=0.06, contrast=0.5, saturation=0.2, vibrance=0.1, split=0.5, shadow_tint=(-0.25, 0.1, 0.3), highlight_tint=(0.3, 0.12, -0.18)),
    "sony-night": FilmLook(wb=(1.0, 1.0, 1.03), black_point=0.12, contrast=0.54, saturation=0.22, vibrance=0.08, split=0.4, shadow_tint=(-0.1, -0.05, 0.3), highlight_tint=(0.2, 0.0, 0.1)),
    # 富士
    "fuji-provia": FilmLook(black_point=0.04, contrast=0.34, saturation=0.08, vibrance=0.12, split=0.08, highlight_tint=(0.06, 0.04, -0.02)),
    "fuji-velvia": FilmLook(wb=(1.0, 1.01, 1.0), black_point=0.08, contrast=0.56, saturation=0.32, vibrance=0.1, split=0.18, shadow_tint=(-0.08, 0.1, 0.14), highlight_tint=(0.1, 0.06, -0.06)),
    "fuji-classic": FilmLook(wb=(1.0, 1.01, 0.99), channel_gamma=(1.0, 0.97, 1.04), black_point=0.06, contrast=0.46, saturation=-0.16, vibrance=0.06, split=0.22, shadow_tint=(-0.05, 0.05, 0.1), highlight_tint=(0.2, 0.12, -0.12)),
    "fuji-nostalgic": FilmLook(wb=(1.05, 1.0, 0.93), black_point=-0.03, contrast=0.36, saturation=-0.04, vibrance=0.08, split=0.28, shadow_tint=(0.1, 0.05, -0.04), highlight_tint=(0.26, 0.16, -0.16)),
}


def named_look_profile(name: str) -> Profile | None:
    look = _NAMED_LOOKS.get(name)
    return Profile(source="exact", notes=[name], film=look) if look else None
