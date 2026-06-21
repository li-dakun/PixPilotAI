"""插件系统：宿主发现 5 类内置插件，/plugins 路由返回完整清单。"""

from __future__ import annotations


def test_plugins_route_lists_five_types(app_client):
    r = app_client.get("/plugins")
    assert r.status_code == 200
    data = r.json()
    assert set(data["types"]) == {"import", "export", "retouch", "model", "workflow"}
    assert data["count"] == 5
    for t in data["types"]:
        assert len(data["groups"][t]) >= 1, f"扩展点 {t} 应至少有一个内置插件"


def test_plugin_host_get_by_type():
    from pixpilot_engine.context import get_context
    from pixpilot_engine.plugins.contracts import PluginType

    ctx = get_context()
    exporter = ctx.plugins.get(PluginType.EXPORT, "builtin.folder")
    assert exporter is not None
    assert exporter.manifest.type == PluginType.EXPORT
    assert ctx.plugins.get(PluginType.WORKFLOW, "builtin.culling") is not None
