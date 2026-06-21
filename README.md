# PixPilotAI

本地优先的 **AI 选片与修图**桌面应用。照片不上传，适合客片、婚礼、商业摄影的隐私与离线工作流。

采用企业级分层架构：**Electron + React + TypeScript + FastAPI + ONNX Runtime + C++ 图像引擎**。
从 V1 起预留导入 / 导出 / 修图 / 模型 / 工作流 5 类插件扩展点。

> 架构总览见 [docs/architecture/overview.md](docs/architecture/overview.md)；

## 能力

**导入与资产库**

- 拖拽文件夹本地扫描/解码/缩略图（含 RAW/HEIC），实时增长的网格
- EXIF 解析 + SQLite 资产库，相薄（album）列表与分类管理

**AI 选片**
- 多层评分：技术 / 构图 / 审美 / 专项层 + 综合等级 + 问题标签
- 智能分类与相薄重建、相似/连拍聚类、自动分级、时间线分段
- 人工复核工作流：三档状态、收藏、对比视图与「擂台」式逐张取舍
- 摄影师「数字分身」偏好学习：全局样本 + warm start 持续训练，持久化到磁盘，反复标记自我修复误判

**模型**
- 可插拔模型包（basic / pro），可在线下载与切换
- 深度模型开关 + 自定义评分权重（开启时纳入专项层重算）
- CLIP 语义、人脸识别、目标识别，统一 ONNX Runtime 推理（registry 管理）

**精修编辑器（OpenCV 本地引擎，非破坏渲染）**
- 基础影调：白平衡 / 曝光 / 对比 / 高光阴影 / 黑白电平 / 自然饱和度
- 色调曲线、HSL / 8 色相颜色混合器、内置 LUT 滤镜
- 人像精修：肤质磨皮、清晰度、细节与光学校正、眼睛提亮、瘦脸、五官（landmark）液化、妆容
- 确定性修图预览/副本（内置 LocalRetouch 插件），导出为非破坏 JPEG

**预设**
- 导入相机/Lightroom 预设：`.cube/.3dl/.lut/.look/.csp`、尼康 `.ncp/.np2/.np3`、佳能 `.pf2/.pf3/.cff` 等
- 从「标准直出 / 套用预设」对齐图像对实测拟合 3D LUT，逐像素复刻厂商私有色彩（如尼康 NP3）

**导出 / 插件**
- 选中照片按标签复制到原目录下子文件夹（保持原文件名，非破坏）
- V1 起预留 5 类扩展点：导入 / 导出 / 修图 / 模型 / 工作流；适配 photoshop / pixpilot-native / manifest 三类适配器，内置插件可热替为外置投放

## 快速开始

```bash
npm install        # 前端依赖（npm workspaces）
npm run setup:py   # 引擎 Python 依赖 + 编译 C++ 图像引擎（engine/.venv）
npm run dev        # 启动桌面端，主进程自动拉起本地引擎
```

把照片文件夹拖进窗口（或点“选择文件夹”），网格随扫描实时增长。

## 仓库结构（npm workspaces monorepo）

```
apps/desktop/      Electron 桌面端（main 分层 core/sidecar/ipc；renderer）
packages/contracts/ 跨进程共享 TS 契约（DTO / IPC / 插件类型）
engine/            FastAPI 本地引擎（api/domain/infra/ml/imaging/plugins）
native/image_engine/ C++ 图像引擎（pybind11）
plugins/           外置插件投放目录（Phase 3）
docs/architecture/ 架构总览 / ADR / 插件说明
```

## 常用命令

| 命令 | 说明 |
|---|---|
| `npm run dev` | 开发模式（HMR） |
| `npm run typecheck` | 全量 TS 类型检查 |
| `npm run lint` / `npm run format` | ESLint / Prettier |
| `npm run build` | 构建到 `apps/desktop/out/` |
| `npm run build:native` | 编译 C++ 图像引擎 |
| `npm run test:engine` | 引擎 pytest |

## 排障

- **Electron 下载慢**：`ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/ npm install`
- **引擎启动失败**：看终端 `[engine]` 日志；通常是没跑 `npm run setup:py`
- **单独调试引擎**：`engine/.venv/bin/python -m pixpilot_engine --port 8765 --data-dir /tmp/pp_data`，
  然后 `curl http://127.0.0.1:8765/health` 与 `curl http://127.0.0.1:8765/plugins`
- **指定 Python**：`SIDECAR_PYTHON=/path/to/python npm run dev`

更多开发约定见 [CONTRIBUTING.md](CONTRIBUTING.md)。
