#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT/engine"

PY="${PYTHON:-python3}"
echo "使用 $($PY --version) 创建虚拟环境 engine/.venv ..."
"$PY" -m venv .venv
.venv/bin/pip install --upgrade pip --quiet
.venv/bin/pip uninstall -y opencv-python-headless >/dev/null 2>&1 || true
.venv/bin/pip install --constraint constraints.txt -r requirements.txt
.venv/bin/python - <<'PY'
import sys

expected = {
    "numpy": "1.26.4",
    "cv2": "4.10.0",
}

for module_name, version in expected.items():
    module = __import__(module_name)
    actual = getattr(module, "__version__", "")
    if actual != version:
        raise SystemExit(f"{module_name} 版本异常: 期望 {version}, 实际 {actual}")

import pydantic

if not pydantic.__version__.startswith("1."):
    raise SystemExit(f"pydantic 版本异常: 期望 1.x, 实际 {pydantic.__version__}")

try:
    import insightface  # noqa: F401
except Exception as exc:
    raise SystemExit(f"insightface 导入失败: {exc}") from exc

print("✔ 依赖验证通过：numpy 1.26.4 + OpenCV 4.10 + pydantic v1")
PY

echo ""
echo "→ 编译 C++ 图像引擎 (pixpilot_image_engine) ..."
bash "$ROOT/scripts/build-native.sh"

echo ""
echo "✔ PixPilotAI 引擎依赖安装完成"
echo "  已启用 RAW/HEIC 支持（Canon/Nikon/Fujifilm/Sony RAW 依赖 rawpy）"
echo "  已编译 C++ 图像引擎（修图/编辑预览走 native 加速，PIL 回退兜底）"
