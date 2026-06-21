"""内置导入插件：本地文件夹导入（包装 domain.scanning.Scanner）。"""

from __future__ import annotations

import os
from pathlib import Path

from ...domain.scanning import SUPPORTED_EXTS
from ..contracts import ImporterPlugin, PluginManifest, PluginType


class FolderImporter(ImporterPlugin):
    def __init__(self, ctx) -> None:
        super().__init__(
            PluginManifest(
                id="builtin.folder",
                type=PluginType.IMPORT,
                name="本地文件夹导入",
                description="遍历文件夹导入常见图片与 RAW/HEIC，后台扫描入库。",
                capabilities=["folder", "recursive", "raw", "heic"],
            )
        )
        self.ctx = ctx

    def discover(self, source: str) -> dict:
        root = Path(source).expanduser()
        if root.is_file():
            root = root.parent
        count = 0
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for name in filenames:
                if not name.startswith(".") and Path(name).suffix.lower() in SUPPORTED_EXTS:
                    count += 1
        return {"source": str(root), "supported_files": count}

    def ingest(self, source: str) -> dict:
        root = Path(source).expanduser()
        if root.is_file():
            root = root.parent
        job = self.ctx.scanner.start_scan(root)
        return {"job_id": job.id, "root": str(root)}
