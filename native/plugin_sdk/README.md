# PixPilot C++ 修图插件 ABI

插件以动态库形式交付，并导出 `pixpilot_get_plugin_api`。宿主先校验 ABI 版本和必需函数，
再传入 RGB/RGBA 图像缓冲区及 JSON 参数。UI 参数由 `parameter_schema_json` 描述，因此无需
修改桌面端即可展示新的滑块、分段按钮、区块开关和预设。

传统 Photoshop `.plugin` / `.8bf` 与安装器不属于该 ABI，应用只登记其外部位置并使用
兼容参数面板，不会复制、静默安装或直接加载第三方商业二进制。
