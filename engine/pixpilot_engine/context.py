"""应用上下文 / 轻量依赖装配（DI 容器）。

把基础设施（Scanner→Database/ModelRegistry）、领域服务与插件宿主组装在一起，
api 层通过 deps.get_context() 取用。单例，在引擎启动时 build_context() 构建。
"""

from __future__ import annotations

from .config import Settings
from .domain import scoring_config
from .domain.editing_service import EditingService
from .domain.export_service import ExportService
from .domain.retouch_service import RetouchService
from .domain.scanning import Scanner
from .plugins.host import PluginHost


class AppContext:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        # 评分规则（可动态配置的三大维度及子类型权重）：绑定本地持久化文件并加载
        scoring_config.init(settings.data_dir)
        # 基础设施 + 领域编排
        self.scanner = Scanner(settings.data_dir, bundled_models=settings.bundled_models)
        # 领域服务
        self.retouch = RetouchService(self.scanner)
        self.editing = EditingService(self.scanner)
        self.export = ExportService(self.scanner)
        # 插件宿主（本地存储优先：外置插件目录在 data_dir/plugins）
        self.plugins = PluginHost(self, external_dir=settings.data_dir / "plugins")

    @property
    def registry(self):
        return self.scanner.registry

    @property
    def db(self):
        return self.scanner.db


_ctx: AppContext | None = None


def build_context(settings: Settings) -> AppContext:
    global _ctx
    _ctx = AppContext(settings)
    return _ctx


def get_context() -> AppContext:
    if _ctx is None:
        raise RuntimeError("AppContext 未初始化")
    return _ctx
