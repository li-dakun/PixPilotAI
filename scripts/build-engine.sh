#!/usr/bin/env bash
# 用 PyInstaller 把本地引擎冻结成独立可执行文件（onedir），随安装包分发，用户机器无需装 Python。
# 产物：engine/dist/pixpilot-engine/pixpilot-engine（+ _internal/）。
# electron-builder 通过 extraResources 把该目录投放到 resourcesPath/engine。
#
# 前置要求（重要）：
#   1. 必须用【稳定版】Python 构建（3.11/3.12 正式版）。当前 engine/.venv 是 3.11.0b2 beta，
#      PyInstaller 不保证支持、且绝不应分发 beta 运行时——请先用稳定版重建 venv：
#        python3.12 -m venv engine/.venv && engine/.venv/bin/pip install -r engine/requirements.txt
#   2. 跨平台：本脚本在 macOS/Linux 产出对应平台二进制；Windows 需在 Windows 上另跑（.exe）。
#   3. 真正可分发还需对 .app 做【代码签名 + 公证】(macOS) / 签名 (Windows)，否则系统会拦截。
#      这步需要开发者证书，不在本脚本范围内（在 electron-builder 的 mac.notarize / win.sign 配置）。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
PY="${SIDECAR_PYTHON:-$ROOT/engine/.venv/bin/python}"

if [ ! -x "$PY" ]; then
  echo "✗ 找不到 Python：$PY（设置 SIDECAR_PYTHON 或先建 engine/.venv）" >&2
  exit 1
fi

VER="$("$PY" -c 'import sys;print(".".join(map(str,sys.version_info[:3])),sys.version_info.releaselevel)')"
echo "[build-engine] Python: $VER"
case "$VER" in
  *beta*|*alpha*|*candidate*)
    echo "✗ 当前是预发布版 Python（$VER）。请用稳定版重建 engine/.venv 后再打包。" >&2
    exit 2 ;;
esac

echo "[build-engine] 安装/校验 PyInstaller…"
"$PY" -m pip install -q "pyinstaller>=6.6" >/dev/null

cd "$ROOT/engine"
rm -rf build/pyi dist/pixpilot-engine

# 重 ML 依赖用 --collect-all 一次性带齐 子模块 / 动态库 / 数据文件（模型清单、native .so 等）。
"$PY" -m PyInstaller --noconfirm --clean \
  --name pixpilot-engine \
  --distpath dist --workpath build/pyi \
  --collect-all onnxruntime \
  --collect-all insightface \
  --collect-all cv2 \
  --collect-all rawpy \
  --collect-all pillow_heif \
  --collect-all tokenizers \
  --collect-submodules uvicorn \
  --collect-submodules fastapi \
  --collect-submodules pixpilot_engine \
  --hidden-import pixpilot_engine \
  pyinstaller_entry.py

BIN="dist/pixpilot-engine/pixpilot-engine"
echo "[build-engine] 冒烟测试：$BIN 能否启动并响应 /health"
"./$BIN" --port 8799 --data-dir "$(mktemp -d)" &
EPID=$!
ok=0
for i in $(seq 1 30); do
  if curl -sf http://127.0.0.1:8799/health >/dev/null 2>&1; then ok=1; break; fi
  sleep 1
done
kill "$EPID" 2>/dev/null || true
[ "$ok" = 1 ] && echo "✓ 引擎二进制启动正常：$ROOT/engine/$BIN" || { echo "✗ 引擎二进制未能响应 /health" >&2; exit 3; }
