"""导出服务（domain）：把选中照片复制到各自所在目录下的「{label}」子文件夹。

保持原始文件名，非破坏（复制而非移动）。/export 路由与内置 FolderExporter 插件
都委托到此处。
"""

from __future__ import annotations

import os
import shutil


class ExportService:
    def __init__(self, scanner) -> None:
        self.scanner = scanner

    def export(self, ids: list[int], label: str) -> dict:
        scanner = self.scanner
        label = (label or "导出").strip().replace("/", "_").replace("\\", "_") or "导出"
        exported: list = []
        skipped = 0
        for pid in ids:
            p = scanner.db.get_photo(pid)
            if not p or not p.get("path") or not os.path.exists(p["path"]):
                skipped += 1
                continue
            src = p["path"]
            outdir = os.path.join(os.path.dirname(src), label)
            os.makedirs(outdir, exist_ok=True)
            base = os.path.basename(src)
            dest = os.path.join(outdir, base)
            if os.path.exists(dest):
                skipped += 1
                continue
            try:
                shutil.copy2(src, dest)
                exported.append(dest)
            except Exception as e:
                print(f"[export-fail] {src}: {e}", flush=True)
                skipped += 1
        dirs = sorted({os.path.dirname(d) for d in exported})
        print(f"[export] {label}: 导出 {len(exported)} 张, 跳过 {skipped}", flush=True)
        return {"exported": len(exported), "skipped": skipped, "label": label, "dirs": dirs}
