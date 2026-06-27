"""构建 ViT-L/14 文本特征库并验证 open_clip 接入是否正确（图文空间对齐 + 与 B/32 对照）。"""

from __future__ import annotations

import os
import sqlite3
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageOps

from pixpilot_engine.domain.scanning import RAW_EXTS
from pixpilot_engine.ml.clip_engine import BANK_FILE, CLIPEngine, build_text_bank

DATA = Path(os.path.expanduser("~/Library/Application Support/PhotoMind AI/data"))
MODELS = DATA / "models"
L14 = MODELS / "clip_l14"
ANALYSIS_LONG_EDGE = 960


def prep(path: Path) -> Image.Image:
    if path.suffix.lower() in RAW_EXTS:
        import rawpy

        with rawpy.imread(str(path)) as raw:
            t = raw.extract_thumb()
            img = Image.open(BytesIO(t.data)) if t.format == rawpy.ThumbFormat.JPEG else Image.fromarray(t.data)
            img.load()
    else:
        img = Image.open(path)
    img = ImageOps.exif_transpose(img)
    if img.mode != "RGB":
        img = img.convert("RGB")
    if max(img.size) > ANALYSIS_LONG_EDGE:
        img.thumbnail((ANALYSIS_LONG_EDGE, ANALYSIS_LONG_EDGE), Image.LANCZOS)
    return img


def samples(limit=12):
    con = sqlite3.connect(str(DATA / "photomind.db"))
    rows = con.execute("select path from photos limit ?", (limit,)).fetchall()
    con.close()
    return [Path(r[0]) for r in rows if r and r[0] and Path(r[0]).is_file()]


def main() -> int:
    # 1) 构建 L/14 文本特征库
    if not (L14 / BANK_FILE).exists():
        print("[l14] 构建文本特征库（open_clip 文本编码器）…", flush=True)
        info = build_text_bank(L14, model_label="CLIP ViT-L/14")
        print(f"[l14] bank: {info}", flush=True)
    else:
        print("[l14] bank 已存在，跳过构建", flush=True)

    # 2) 加载 L/14 与 B/32 引擎
    l14 = CLIPEngine(L14)
    b32 = CLIPEngine(MODELS / "clip")
    print(f"[l14] available={l14.available()} model={l14.model_label} input={l14._input}", flush=True)
    if not l14.available():
        print(f"[l14] ERROR: {l14.error()}", flush=True)
        return 2
    dim = l14._bank["cat_emb"].shape[1]
    print(f"[l14] 文本特征维度={dim}（L/14 应为 768）", flush=True)

    # 3) 图文对齐自检：嵌入应单位范数；同图分类应给出合理门类（非随机）
    imgs = samples()
    print(f"[l14] 用 {len(imgs)} 张库内样图对照 B/32 vs L/14：", flush=True)
    agree = 0
    n = 0
    for p in imgs:
        a = prep(p)
        rb = b32.classify(a) if b32.available() else None
        rl = l14.classify(a)
        cb = rb.get("category") if rb else None
        cl = rl.get("category") if rl else None
        confl = rl.get("confidence") if rl else None
        n += 1
        if cb == cl:
            agree += 1
        print(f"   {p.name}: B32={cb}  L14={cl}({confl})", flush=True)
    print(f"[l14] 与 B/32 门类一致 {agree}/{n}（用于判断空间是否对齐；过低多半接错）", flush=True)
    print("[l14] DONE", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
