#!/usr/bin/env python3
"""从「标准 → 预设应用」参考图对，为某个已导入预设安装精确 3D LUT（旁车 .cube）。

用法：
  python -m tools.install_preset_lut \
      --name "VitalityFilm Pmango" \
      --src /path/标准.jpg --dst /path/套用VitalityFilm.jpg

安装后，渲染该预设会优先使用此实测 LUT，对任意照片逐像素级重放该胶片效果。
--src/--dst 必须是同一画面、像素对齐的两张图（标准直出 vs 套用预设直出）。
"""

from __future__ import annotations

import argparse
import json
import os
import sys

# 允许以脚本方式直接运行（补出包根目录）
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pixpilot_engine.imaging import lut_fit  # noqa: E402


def default_manifest() -> str:
    if sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support/PhotoMind AI")
    elif sys.platform.startswith("win"):
        base = os.path.join(os.environ.get("APPDATA", ""), "PhotoMind AI")
    else:
        base = os.path.expanduser("~/.config/PhotoMind AI")
    return os.path.join(base, "presets", "manifest.json")


def resolve_stored_path(name: str, manifest_path: str) -> str:
    with open(manifest_path, encoding="utf-8") as fh:
        items = json.load(fh)
    matches = [it for it in items if it.get("name") == name]
    if not matches:
        raise SystemExit(f"清单中找不到预设：{name}（清单 {manifest_path}）")
    if len(matches) > 1:
        print(f"警告：有 {len(matches)} 个同名预设，使用第一个。")
    item = matches[0]
    root = os.path.dirname(manifest_path)
    return item.get("stored_path") or os.path.join(root, item["brand"], f"{item['id']}.{item['format']}")


def main() -> None:
    ap = argparse.ArgumentParser(description="为已导入预设安装参考实测 3D LUT")
    ap.add_argument("--name", help="预设显示名（从清单按名查找 stored_path）")
    ap.add_argument("--stored-path", help="直接指定预设文件绝对路径（替代 --name）")
    ap.add_argument("--manifest", default=default_manifest(), help="presets/manifest.json 路径")
    ap.add_argument("--src", required=True, help="标准直出参考图")
    ap.add_argument("--dst", required=True, help="套用该预设后的参考图（与 src 像素对齐）")
    ap.add_argument("--size", type=int, default=33, help="LUT 尺寸（默认 33）")
    args = ap.parse_args()

    if not args.stored_path and not args.name:
        raise SystemExit("需提供 --name 或 --stored-path 其一")
    stored = args.stored_path or resolve_stored_path(args.name, args.manifest)
    if not os.path.isfile(stored):
        raise SystemExit(f"预设文件不存在：{stored}")

    out_cube = stored + ".cube"  # 旁车命名：引擎会优先读取
    title = args.name or os.path.basename(stored)
    metrics = lut_fit.fit_lut_from_files(args.src, args.dst, out_cube, size=args.size, title=title)

    print("已安装精确 LUT：", out_cube)
    print(f"  自验证 平均误差 {metrics['mean_abs_err']:.2f} / 255  (p95 {metrics['p95_err']:.0f}；无处理基线 {metrics['baseline_err']:.2f})")
    if metrics["mean_abs_err"] > 8.0:
        print("  ⚠ 误差偏大：请确认 src/dst 为同一画面且像素对齐（未裁剪/缩放/旋转）。")
    else:
        print("  ✓ 拟合良好，选中该预设即可逐像素级重放效果。")


if __name__ == "__main__":
    main()
