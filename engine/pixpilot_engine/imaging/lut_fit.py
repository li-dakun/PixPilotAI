"""从「标准 → 预设应用」的像素对齐图像对，实测拟合一个 3D LUT（.cube）。

用于相机预设（如尼康 NP3 Flexible Color Picture Control）的厂商私有色彩处理：
其数学不公开，但只要拿到同一画面的「标准直出」与「套用该预设后直出」两张对齐图，
就能把两者间的全局色彩映射拟合成 3D LUT，对任意照片重放该预设，达到逐像素级一致。

拟合：把每个源像素按 RGB 量化到 N×N×N 网格，累计对应目标像素均值得到已知格；
空格以恒等为先验、对未知格做扩散填充；输出标准 Adobe .cube。
"""

from __future__ import annotations

import numpy as np

_MAX_SAMPLES = 6_000_000


def fit_lut(src_rgb: np.ndarray, dst_rgb: np.ndarray, size: int = 33, diffuse_iters: int = 24) -> np.ndarray:
    """拟合 3D LUT。src/dst 为像素对齐的 RGB uint8；返回 (N,N,N,3) float[0,1]，按 [r,g,b] 索引。"""
    if src_rgb.shape != dst_rgb.shape:
        raise ValueError(f"参考图尺寸不一致: {src_rgb.shape} vs {dst_rgb.shape}")
    n = int(size)
    s = src_rgb.reshape(-1, 3).astype(np.float32) / 255.0
    d = dst_rgb.reshape(-1, 3).astype(np.float32) / 255.0
    if s.shape[0] > _MAX_SAMPLES:  # 大图下采样像素，保证速度
        sel = np.random.default_rng(0).choice(s.shape[0], _MAX_SAMPLES, replace=False)
        s, d = s[sel], d[sel]

    idx = np.clip(np.round(s * (n - 1)).astype(np.int32), 0, n - 1)
    flat = (idx[:, 0] * n + idx[:, 1]) * n + idx[:, 2]
    acc = np.zeros((n * n * n, 3), np.float64)
    cnt = np.zeros(n * n * n, np.float64)
    np.add.at(acc, flat, d)
    np.add.at(cnt, flat, 1.0)

    lut = np.zeros((n * n * n, 3), np.float32)
    filled = cnt > 0
    lut[filled] = (acc[filled] / cnt[filled, None]).astype(np.float32)

    # 空格以恒等为先验
    gi, gj, gk = np.meshgrid(np.arange(n), np.arange(n), np.arange(n), indexing="ij")
    ident = np.stack([gi, gj, gk], -1).reshape(-1, 3).astype(np.float32) / (n - 1)
    lut[~filled] = ident[~filled]

    # 仅对空格做邻域扩散填充（已知格保持不变）
    cube = lut.reshape(n, n, n, 3)
    known = filled.reshape(n, n, n)[..., None]
    for _ in range(diffuse_iters):
        pad = np.pad(cube, ((1, 1), (1, 1), (1, 1), (0, 0)), mode="edge")
        neigh = (
            pad[2:, 1:-1, 1:-1] + pad[:-2, 1:-1, 1:-1]
            + pad[1:-1, 2:, 1:-1] + pad[1:-1, :-2, 1:-1]
            + pad[1:-1, 1:-1, 2:] + pad[1:-1, 1:-1, :-2]
        ) / 6.0
        cube = np.where(known, cube, neigh)
    return np.clip(cube, 0.0, 1.0)


def write_cube(cube: np.ndarray, path: str, title: str = "PixPilot derived LUT") -> None:
    """写出标准 Adobe .cube（red 变化最快）。"""
    n = cube.shape[0]
    lines = [f'TITLE "{title}"', f"LUT_3D_SIZE {n}", "DOMAIN_MIN 0.0 0.0 0.0", "DOMAIN_MAX 1.0 1.0 1.0", ""]
    # cube[r,g,b]；.cube 要求 r 最快，故按 b、g、r 顺序遍历
    out = cube.transpose(2, 1, 0, 3).reshape(-1, 3)  # -> 顺序 [b,g,r]，r 最快
    lines += [f"{v[0]:.6f} {v[1]:.6f} {v[2]:.6f}" for v in out]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")


def fit_lut_from_files(src_path: str, dst_path: str, out_cube: str, size: int = 33, title: str | None = None) -> dict:
    """从两张图片文件拟合并写出 .cube；返回拟合误差等指标（自验证）。"""
    import cv2

    src = cv2.imread(src_path)
    dst = cv2.imread(dst_path)
    if src is None or dst is None:
        raise FileNotFoundError(f"无法读取: {src_path if src is None else dst_path}")
    if dst.shape != src.shape:  # 容许目标分辨率不同：缩放到源
        dst = cv2.resize(dst, (src.shape[1], src.shape[0]), interpolation=cv2.INTER_AREA)
    src_rgb = cv2.cvtColor(src, cv2.COLOR_BGR2RGB)
    dst_rgb = cv2.cvtColor(dst, cv2.COLOR_BGR2RGB)
    cube = fit_lut(src_rgb, dst_rgb, size=size)
    write_cube(cube, out_cube, title or "PixPilot derived LUT")

    # 自验证：用 LUT 回放源图，与目标比对
    from . import preset_profiles as pp

    prof = pp.load_profile(out_cube, "cube")
    applied = pp.apply_profile(src, prof, 1.0) if prof else src
    err = np.abs(cv2.cvtColor(applied, cv2.COLOR_BGR2RGB).astype(int) - dst_rgb.astype(int))
    base = np.abs(src_rgb.astype(int) - dst_rgb.astype(int))
    return {
        "out": out_cube,
        "size": size,
        "mean_abs_err": float(err.mean()),
        "p95_err": float(np.percentile(err, 95)),
        "baseline_err": float(base.mean()),
    }
