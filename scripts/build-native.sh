#!/usr/bin/env bash
# 编译并安装 C++ 图像引擎(pixpilot_image_engine)到 engine 的 venv。
# 用法: bash scripts/build-native.sh
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_PY="${SIDECAR_PYTHON:-$ROOT/engine/.venv/bin/python}"

if [ ! -x "$VENV_PY" ]; then
  echo "[build-native] 找不到 engine venv ($VENV_PY)，请先运行 npm run setup:py" >&2
  exit 1
fi

echo "[build-native] python: $VENV_PY"
echo "[build-native] 确保构建工具 (setuptools/wheel/pybind11) ..."
"$VENV_PY" -m pip install --quiet -U "setuptools>=68" wheel
# pybind11 固定 2.x：3.x 依赖的 PyCode_GetVarnames 在本机 Python 3.11.0b2 beta 缺失
"$VENV_PY" -m pip install --quiet "pybind11>=2.11,<3"

echo "[build-native] 编译扩展 (clang, C++17) ..."
cd "$ROOT/native/image_engine"
"$VENV_PY" -m pip install --no-build-isolation --force-reinstall .

"$VENV_PY" - <<'PY'
import numpy as np, pixpilot_image_engine as e
img = (np.random.rand(8, 8, 3) * 255).astype("uint8")
assert e.adjust(img, 1.05, 1.03, 1.05).shape == (8, 8, 3)
assert e.resize(img, 16, 12).shape == (12, 16, 3)
assert e.gaussian_blur(img, 1.2).shape == (8, 8, 3)
assert e.unsharp(img, 1.4, 1.6).shape == (8, 8, 3)
print("[build-native] OK", e.__version__)
PY
