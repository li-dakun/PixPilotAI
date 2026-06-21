"""内置工作流插件：默认选片流程（编排导入→扫描→评分→聚类→分类→分级→导出）。

V1 提供步骤声明与启动入口（run 触发本地文件夹导入并入库；扫描完成后会自动
分类/应用偏好）。完整可视化编排留待后续阶段。
"""

from __future__ import annotations

from ..contracts import PluginManifest, PluginType, WorkflowPlugin


class DefaultCullingWorkflow(WorkflowPlugin):
    STEPS = ["导入", "扫描解码", "AI 评分", "相似聚类", "智能分类", "自动分级", "导出精选"]

    def __init__(self, ctx) -> None:
        super().__init__(
            PluginManifest(
                id="builtin.culling",
                type=PluginType.WORKFLOW,
                name="默认选片工作流",
                description="本地 AI 选片标准流水线：导入→扫描→评分→聚类→分类→分级→导出。",
                capabilities=["import", "score", "cluster", "classify", "grade", "export"],
            )
        )
        self.ctx = ctx

    def steps(self) -> list[str]:
        return list(self.STEPS)

    def run(self, root: str) -> dict:
        importer = self.ctx.plugins.get(PluginType.IMPORT, "builtin.folder")
        started = importer.ingest(root) if importer else {}
        return {"workflow": self.manifest.id, "steps": self.steps(), "started": started}
