"""下载基础模型包并验证 CLIP 智能分类真正生效（一次性运维脚本）。"""

from __future__ import annotations

import os
import sqlite3
import sys
from pathlib import Path

from pixpilot_engine.ml.registry import ModelRegistry

DATA = Path(os.path.expanduser("~/Library/Application Support/PhotoMind AI/data"))
MODELS = DATA / "models"


def sample_image_paths(limit: int = 5) -> list[str]:
    db = DATA / "photomind.db"
    if not db.is_file():
        return []
    con = sqlite3.connect(str(db))
    try:
        rows = con.execute("select path from photos limit ?", (limit,)).fetchall()
    except Exception:
        rows = []
    finally:
        con.close()
    return [r[0] for r in rows if r and r[0] and Path(r[0]).is_file()]


def main() -> int:
    print(f"[verify] models dir: {MODELS}", flush=True)
    reg = ModelRegistry(MODELS)

    print("[verify] 下载 basic 模型包（视觉+文本+分词器，并本地构建特征库）…", flush=True)
    res = reg.download_pack("basic")
    print(f"[verify] download ok={res['ok']} downloaded={res.get('downloaded')}", flush=True)
    if res.get("failed"):
        print(f"[verify] FAILED: {res['failed']}", flush=True)

    clip = reg.clip
    print(f"[verify] clip.files_ready={clip.files_ready()}", flush=True)
    avail = clip.available()
    print(f"[verify] clip.available={avail} model={clip.model_label} provider={clip.provider_label()}", flush=True)
    if not avail:
        print(f"[verify] clip error: {clip.error()}", flush=True)
        return 2

    from PIL import Image

    imgs = sample_image_paths()
    if not imgs:
        print("[verify] 库中无可读样图，跳过分类验证（但 CLIP 已 available）。", flush=True)
        return 0
    print(f"[verify] 用 {len(imgs)} 张库内样图验证分类：", flush=True)
    for p in imgs:
        try:
            im = Image.open(p)
            out = clip.classify(im)
            cat = out.get("category") if out else None
            conf = out.get("confidence") if out else None
            unc = out.get("uncertain") if out else None
            print(f"   {Path(p).name}: -> {cat}  conf={conf}  uncertain={unc}", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"   {Path(p).name}: 分类失败 {e}", flush=True)
    print("[verify] DONE", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
