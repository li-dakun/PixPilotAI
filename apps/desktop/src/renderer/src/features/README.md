# features/ — 功能切片（Phase 2 占位）

Phase 2 将在 UI 产物不变的前提下，把 `app/App.tsx` 按功能切片拆分到此目录：

- `library/` 照片网格与筛选
- `groups/` 相似聚类/连拍
- `timeline/` 时间线
- `review/` 人工复核（对比/擂台/状态）
- `retouch/` 智能修图面板
- `editor/` 核心精修编辑器
- `models/` 模型包与权重
- `plugins/` 插件中心（消费 `services/api.listPlugins()`）

各切片通过 `services/api` 访问引擎，经 `shared/` 复用 UI 与工具。
