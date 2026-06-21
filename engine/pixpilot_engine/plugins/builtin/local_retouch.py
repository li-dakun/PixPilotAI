"""内置修图插件：本地确定性修图（包装 domain.retouch_service.RetouchService）。"""

from __future__ import annotations

from ..contracts import PluginManifest, PluginType, RetouchPlugin


class LocalRetouch(RetouchPlugin):
    def __init__(self, ctx) -> None:
        super().__init__(
            PluginManifest(
                id="builtin.local",
                type=PluginType.RETOUCH,
                name="本地智能修图",
                description="确定性的本地修图管线：影调/磨皮/锐化/背景虚化/证件底，C++ 引擎加速。",
                capabilities=["natural", "studio", "wedding", "id", "non-destructive"],
            )
        )
        self.ctx = ctx

    def render(self, photo_id: int, recipe: str, values: dict, prompt: str, export: bool) -> dict:
        return self.ctx.retouch.render(photo_id, recipe, values, prompt, export)
