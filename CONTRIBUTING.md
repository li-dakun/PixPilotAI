# 贡献指南

## 环境准备

```bash
# 1. 前端依赖（npm workspaces，首次会下载 Electron）
npm install

# 2. 引擎 Python 依赖 + 编译 C++ 图像引擎（创建 engine/.venv）
npm run setup:py
```

## 开发

```bash
npm run dev          # 启动桌面端（electron-vite，HMR）；主进程自动拉起本地引擎
```

把任意照片文件夹拖入窗口（或点“选择文件夹”），网格随扫描实时增长。

## 质量门禁

| 命令 | 说明 |
|---|---|
| `npm run typecheck` | 全量 TS 类型检查（contracts + desktop） |
| `npm run lint` | ESLint（flat config） |
| `npm run format` | Prettier 格式化 |
| `npm run build` | electron-vite 构建到 `apps/desktop/out/` |
| `npm run build:native` | 单独编译 C++ 图像引擎 |
| `npm run test:engine` | 引擎 pytest |
| `engine/.venv/bin/python -m ruff check engine/pixpilot_engine` | 引擎 lint |
| `engine/.venv/bin/python -m black engine/pixpilot_engine` | 引擎格式化 |

提交前请保证 `typecheck` / `lint` / `test:engine` 通过；CI 会再跑一遍（见 `.github/workflows/ci.yml`）。

## 分层约定

- 引擎：`api` 只做路由与校验 → 调 `domain` 服务；`domain` 不依赖 FastAPI（用 `EngineError`）；
  基础设施在 `infra`，模型在 `ml`，图像在 `imaging`。
- 桌面端：主进程 `core/sidecar/ipc` 分离；IPC 通道名与 `window.api` 形状统一来自
  `@pixpilot/contracts`；渲染层经 `services/api` 访问引擎。
- 新能力优先以**插件**形式接入（见 `docs/architecture/plugins.md`）。

## 约束

- 本地优先、非破坏：高风险动作（删除/覆盖）须可撤销、可追踪。
- 前端 UI 视觉改动需谨慎，保持现有风格一致。
- 引擎仅监听 `127.0.0.1`。
