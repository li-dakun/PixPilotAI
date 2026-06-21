"""插件契约（V1 预留 5 类扩展点）。

PixPilotAI 从 V1 起就把核心能力收敛到统一的插件契约后面，便于后续以内置/外置
插件方式扩展，而不改动 api 与 domain 主干：

  - import   导入：发现并摄入照片源（文件夹 / RAW 配对 / 相机卡 / 云端…）
  - export   导出：把选片结果输出（子文件夹 / XMP / Lightroom / ZIP…）
  - retouch  修图：配方 / 局部算子 / 渲染（本地确定性 / 风格包 / 生成式…）
  - model    模型：提供推理能力（评分 / 分类 / 人脸 / 目标 / CLIP…）
  - workflow 工作流：编排步骤管线（默认选片流程 / 自定义流水线…）

内置插件包装现有 domain 服务；外置插件未来从顶层 plugins/ 目录加载（host 已预留）。
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from enum import Enum


class PluginType(str, Enum):
    IMPORT = "import"
    EXPORT = "export"
    RETOUCH = "retouch"
    MODEL = "model"
    WORKFLOW = "workflow"


@dataclass
class PluginManifest:
    id: str
    type: PluginType
    name: str
    version: str = "1.0.0"
    description: str = ""
    capabilities: list[str] = field(default_factory=list)
    builtin: bool = True

    def to_dict(self) -> dict:
        d = asdict(self)
        d["type"] = self.type.value
        return d


class Plugin(ABC):
    """所有插件的基类。子类用 type 标明所属扩展点并提供 manifest。"""

    type: PluginType

    def __init__(self, manifest: PluginManifest) -> None:
        self.manifest = manifest


class ImporterPlugin(Plugin):
    type = PluginType.IMPORT

    @abstractmethod
    def discover(self, source: str) -> dict:
        """探查照片源，返回可导入数量等信息（不落库）。"""

    @abstractmethod
    def ingest(self, source: str) -> dict:
        """把照片源摄入本地库，返回任务/结果。"""


class ExporterPlugin(Plugin):
    type = PluginType.EXPORT

    @abstractmethod
    def export(self, ids: list[int], label: str) -> dict:
        """导出指定照片，返回导出结果。"""


class RetouchPlugin(Plugin):
    type = PluginType.RETOUCH

    @abstractmethod
    def render(self, photo_id: int, recipe: str, values: dict, prompt: str, export: bool) -> dict:
        """对一张照片应用修图并返回结果（非破坏）。"""


class ModelPlugin(Plugin):
    type = PluginType.MODEL

    @abstractmethod
    def status(self) -> dict:
        """返回该模型/模型包的就绪状态与能力。"""


class WorkflowPlugin(Plugin):
    type = PluginType.WORKFLOW

    @abstractmethod
    def steps(self) -> list[str]:
        """返回该工作流的有序步骤名。"""

    @abstractmethod
    def run(self, root: str) -> dict:
        """对给定根目录启动该工作流。"""
