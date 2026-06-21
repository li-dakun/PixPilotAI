"""内置导出插件：复制到子文件夹（包装 domain.export_service.ExportService）。"""

from __future__ import annotations

from ..contracts import ExporterPlugin, PluginManifest, PluginType


class FolderExporter(ExporterPlugin):
    def __init__(self, ctx) -> None:
        super().__init__(
            PluginManifest(
                id="builtin.folder",
                type=PluginType.EXPORT,
                name="子文件夹导出",
                description="把选中照片非破坏式复制到各自目录下的「{label}」子文件夹。",
                capabilities=["copy", "non-destructive", "keep-name"],
            )
        )
        self.ctx = ctx

    def export(self, ids: list[int], label: str) -> dict:
        return self.ctx.export.export(ids, label)
