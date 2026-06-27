<#
  用 PyInstaller 把本地引擎冻结成独立 Windows 可执行文件（onedir），随安装包分发，用户机器无需装 Python。
  产物：engine\dist\pixpilot-engine\pixpilot-engine.exe（+ _internal\）。
  electron-builder 通过 extraResources 把该目录投放到 resourcesPath\engine。

  前置要求：
    1. 必须用【稳定版】Python 构建（3.11/3.12 正式版），并先建好 engine\.venv：
         py -3.12 -m venv engine\.venv
         engine\.venv\Scripts\python -m pip install -r engine\requirements.txt
       （mlx 仅 Apple Silicon，Windows 上 pip 会自动跳过。）
    2. 在 Windows 主机上运行本脚本：powershell -ExecutionPolicy Bypass -File scripts\build-engine.ps1
    3. 真正可分发还需 Windows 代码签名（electron-builder win.sign / 证书），否则 SmartScreen 会拦截。
#>
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Py = $env:SIDECAR_PYTHON
if (-not $Py) { $Py = Join-Path $Root "engine\.venv\Scripts\python.exe" }

if (-not (Test-Path $Py)) {
  Write-Error "找不到 Python：$Py（设置 SIDECAR_PYTHON 或先建 engine\.venv）"
  exit 1
}

$Ver = & $Py -c "import sys;print('.'.join(map(str,sys.version_info[:3])),sys.version_info.releaselevel)"
Write-Host "[build-engine] Python: $Ver"
if ($Ver -match "beta|alpha|candidate") {
  Write-Error "当前是预发布版 Python（$Ver）。请用稳定版重建 engine\.venv 后再打包。"
  exit 2
}

Write-Host "[build-engine] 安装/校验 PyInstaller…"
& $Py -m pip install -q "pyinstaller>=6.6"

Set-Location (Join-Path $Root "engine")
Remove-Item -Recurse -Force "build\pyi", "dist\pixpilot-engine" -ErrorAction SilentlyContinue

# 重 ML 依赖用 --collect-all 一次性带齐 子模块 / 动态库 / 数据文件
& $Py -m PyInstaller --noconfirm --clean `
  --name pixpilot-engine `
  --distpath dist --workpath build\pyi `
  --collect-all onnxruntime `
  --collect-all insightface `
  --collect-all cv2 `
  --collect-all rawpy `
  --collect-all pillow_heif `
  --collect-all tokenizers `
  --collect-submodules uvicorn `
  --collect-submodules fastapi `
  --collect-submodules pixpilot_engine `
  --hidden-import pixpilot_engine `
  pyinstaller_entry.py

$Bin = "dist\pixpilot-engine\pixpilot-engine.exe"
Write-Host "[build-engine] 冒烟测试：$Bin 能否启动并响应 /health"
$Tmp = Join-Path $env:TEMP ("pixpilot-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $Tmp | Out-Null
$Proc = Start-Process -FilePath ".\$Bin" -ArgumentList @("--port", "8799", "--data-dir", $Tmp) -PassThru -WindowStyle Hidden
$ok = $false
for ($i = 0; $i -lt 30; $i++) {
  try {
    Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:8799/health" -TimeoutSec 2 | Out-Null
    $ok = $true; break
  } catch { Start-Sleep -Seconds 1 }
}
if (-not $Proc.HasExited) { Stop-Process -Id $Proc.Id -Force -ErrorAction SilentlyContinue }
if ($ok) {
  Write-Host "✓ 引擎二进制启动正常：$Root\engine\$Bin"
} else {
  Write-Error "✗ 引擎二进制未能响应 /health"
  exit 3
}
