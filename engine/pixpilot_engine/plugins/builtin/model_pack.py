"""内置模型插件：评分/分类/人脸/目标/CLIP 模型包（包装 ml.registry.ModelRegistry）。"""

from __future__ import annotations

from ..contracts import ModelPlugin, PluginManifest, PluginType


class ModelPackPlugin(ModelPlugin):
    def __init__(self, ctx) -> None:
        super().__init__(
            PluginManifest(
                id="builtin.modelpack",
                type=PluginType.MODEL,
                name="深度模型包",
                description="basic/pro 模型包：CLIP 语义、人脸/目标识别、专项评分层；ONNX Runtime 推理。",
                capabilities=["clip", "face", "object", "packs:basic", "packs:pro"],
            )
        )
        self.ctx = ctx

    def status(self) -> dict:
        registry = self.ctx.scanner.registry
        return {
            "deep_enabled": registry.deep_enabled,
            "active_pack": registry.active_pack,
            "packs": registry.pack_status(),
            "capabilities": registry.capabilities_status(),
        }
