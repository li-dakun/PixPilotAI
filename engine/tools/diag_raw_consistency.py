"""诊断 JPG 与 RAW 同一拍摄的分类是否一致——严格复刻扫描期的分析图准备流程。"""

from __future__ import annotations

import os
import sqlite3
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from pixpilot_engine.domain.scanning import RAW_EXTS
from pixpilot_engine.ml.registry import ModelRegistry

DATA = Path(os.path.expanduser("~/Library/Application Support/PhotoMind AI/data"))
ANALYSIS_LONG_EDGE = 960


def load_raw_thumb(path: Path):
    import rawpy

    with rawpy.imread(str(path)) as raw:
        try:
            t = raw.extract_thumb()
            if t.format == rawpy.ThumbFormat.JPEG:
                img = Image.open(BytesIO(t.data))
                img.load()
            else:
                img = Image.fromarray(t.data)
        except Exception:
            rgb = raw.postprocess(half_size=True, use_camera_wb=True)
            img = Image.fromarray(rgb)
    return img


def prep(path: Path) -> Image.Image:
    """与 scanning.py 扫描期完全一致的分析图准备。"""
    if path.suffix.lower() in RAW_EXTS:
        img = load_raw_thumb(path)
    else:
        img = Image.open(path)
    img = ImageOps.exif_transpose(img)
    if img.mode != "RGB":
        img = img.convert("RGB")
    a = img.copy()
    if max(a.size) > ANALYSIS_LONG_EDGE:
        a.thumbnail((ANALYSIS_LONG_EDGE, ANALYSIS_LONG_EDGE), Image.LANCZOS)
    return a


def main() -> int:
    reg = ModelRegistry(DATA / "models")
    clip = reg.clip
    print(f"clip.available={clip.available()} model={clip.model_label}", flush=True)

    con = sqlite3.connect(str(DATA / "photomind.db"))
    rows = con.execute("select path from photos limit 60").fetchall()
    con.close()
    paths = [Path(r[0]) for r in rows if r and r[0] and Path(r[0]).is_file()]

    # 按 stem 配对 JPG 与 RAW
    by_stem: dict[str, dict[str, Path]] = {}
    for p in paths:
        kind = "raw" if p.suffix.lower() in RAW_EXTS else "img"
        by_stem.setdefault(p.stem, {})[kind] = p

    pairs = {s: d for s, d in by_stem.items() if "raw" in d and "img" in d}
    print(f"成对(JPG+RAW)样本: {len(pairs)}", flush=True)
    for stem, d in list(pairs.items())[:8]:
        out = {}
        sizes = {}
        for kind, p in d.items():
            a = prep(p)
            sizes[kind] = a.size
            r = clip.classify(a)
            out[kind] = (r.get("category"), r.get("confidence")) if r else (None, None)
        same = out.get("img", (None,))[0] == out.get("raw", (None,))[0]
        flag = "OK " if same else "DIFF"
        print(
            f"[{flag}] {stem}: JPG{sizes.get('img')}->{out.get('img')}  "
            f"RAW{sizes.get('raw')}->{out.get('raw')}",
            flush=True,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
