"""插件宿主 / 注册表。

启动时发现并注册内置插件（包装现有 domain 服务）。预留对顶层 plugins/ 目录的
外置插件扫描入口（Phase 3 实现磁盘加载与沙箱）。本地存储优先：插件状态随引擎进程，
不依赖网络。
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from .builtin.default_workflow import DefaultCullingWorkflow
from .builtin.folder_exporter import FolderExporter
from .builtin.folder_importer import FolderImporter
from .builtin.local_retouch import LocalRetouch
from .builtin.model_pack import ModelPackPlugin
from .contracts import Plugin, PluginType

BUILTINS = [
    FolderImporter,
    FolderExporter,
    LocalRetouch,
    ModelPackPlugin,
    DefaultCullingWorkflow,
]


class PluginHost:
    def __init__(self, ctx, external_dir: Path | None = None) -> None:
        self.ctx = ctx
        self.external_dir = external_dir
        self._by_type: dict[PluginType, dict[str, Plugin]] = defaultdict(dict)
        self.discover()

    def discover(self) -> None:
        for cls in BUILTINS:
            try:
                self.register(cls(self.ctx))
            except Exception as e:  # 单个插件失败不影响其余
                print(f"[plugins] 内置插件 {cls.__name__} 初始化失败: {e}", flush=True)
        self._discover_external()
        print(f"[plugins] 已注册 {self.count()} 个插件（{len(BUILTINS)} 内置）", flush=True)

    def _discover_external(self) -> None:
        """预留：扫描顶层 plugins/ 目录加载外置插件（manifest.json + 入口）。当前为空实现。"""
        if not self.external_dir or not self.external_dir.is_dir():
            return
        # Phase 3: 解析 manifest、动态导入入口、沙箱校验后 register。

    def register(self, plugin: Plugin) -> None:
        self._by_type[plugin.manifest.type][plugin.manifest.id] = plugin

    def get(self, ptype: PluginType, plugin_id: str) -> Plugin | None:
        return self._by_type.get(ptype, {}).get(plugin_id)

    def of_type(self, ptype: PluginType) -> list[Plugin]:
        return list(self._by_type.get(ptype, {}).values())

    def count(self) -> int:
        return sum(len(v) for v in self._by_type.values())

    def list(self) -> dict:
        """返回按扩展点分组的插件清单（供 /plugins 路由与前端展示）。"""
        groups = {t.value: [] for t in PluginType}
        for ptype, plugins in self._by_type.items():
            for plugin in plugins.values():
                groups[ptype.value].append(plugin.manifest.to_dict())
        return {
            "types": [t.value for t in PluginType],
            "groups": groups,
            "count": self.count(),
        }
