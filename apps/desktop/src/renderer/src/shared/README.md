# shared/ — 跨切片复用（Phase 2 占位）

放置渲染层可复用的 UI 组件（ScoreBar/ScoreLayer/NavItem 等）、hooks 与格式化工具
（`fmtShot`/`fmtSpan`/`imageUrl` 等）。Phase 2 从 `app/App.tsx` 抽取，保持 UI 产物不变。
