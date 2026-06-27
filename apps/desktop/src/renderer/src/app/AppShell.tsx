// 应用外壳：渲染整体布局与各视图（消费 AppStore）。后续把视图切到 features/。
import EditorView from "./EditorView";
import type { SortBy } from "../shared/viewTypes";
import {
  RETOUCH_RECIPES,
  RETOUCH_CONTROLS,
  CATEGORY_COLOR,
  STATUS_LABEL,
  railLogoUrl,
} from "../shared/constants";
import {
  fmtShot,
  fmtSpan,
  basename,
  fmtDate,
  fmtTimeRange,
  imageUrl,
} from "../shared/format";
import { aiSummary } from "../shared/photo";
import { ScoreLayer } from "../shared/components/ScoreLayer";
import { NavItem } from "../shared/components/NavItem";
import { AlbumNavItem } from "../shared/components/AlbumNavItem";
import {
  AlbumIcon,
  SelectionIcon,
  OverviewNavIcon,
  CategoryNavIcon,
  ProblemNavIcon,
  DownBoldIcon,
  UpBoldIcon,
} from "../shared/components/icons";
import { PhotoCard } from "../features/library/PhotoCard";
import { RetouchSideItem } from "../features/retouch/RetouchSideItem";
import { useAppStore } from "./store";
import { DetailPanel } from "../features/review/DetailPanel";
import { Banners } from "../features/shell/Banners";
import { Toolbar } from "../features/shell/Toolbar";
import { PreviewOverlay } from "../features/review/PreviewOverlay";
import { WeightModal } from "../features/models/WeightModal";
import { ScoringRulesModal } from "../features/settings/ScoringRulesModal";
import { NavSidebar } from "../features/nav/NavSidebar";
import { TimelineView } from "../features/timeline/TimelineView";
import { CompareView } from "../features/compare/CompareView";
import { GroupsView } from "../features/groups/GroupsView";
import { ProjectView } from "../features/project/ProjectView";
import { PresetsView } from "../features/presets/PresetsView";

export function AppShell(): React.JSX.Element {
  const {
    info,
    photos,
    job,
    dragging,
    setDragging,
    view,
    setView,
    groups,
    timeline,
    compareIds,
    selected,
    setSelected,
    detail,
    modelsStatus,
    deepModelBusy,
    deepConfigOpen,
    setDeepConfigOpen,
    deepConfigDraft,
    deepConfigModels,
    showWeightModal,
    showScoringModal,
    analysisProgress,
    addToCompare,
    deletePhotos,
    toggleDeepModels,
    deepWeightTotal,
    updateDeepWeight,
    confirmDeepConfig,
    onDrop,
    pick,
    search,
    setSearch,
    filteredPhotos,
    openPreview,
    ready,
    port,
    pct,
    scanning,
    scanned,
    aiAnalyzing,
    total,
    previewPhoto,
    hasProject,
  } = useAppStore();

  return (
    <div
      className={`shell ${view === "editor" ? "editor-mode" : view === "presets" ? "presets-mode" : "detail-open"}`}
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(e) => {
        if (e.target === e.currentTarget) setDragging(false);
      }}
      onDrop={onDrop}
    >
      <div className="body">
        <NavSidebar />

        {view === "editor" ? (
          <EditorView
            photos={photos}
            initialId={selected}
            port={port}
            search={search}
            onSearchChange={setSearch}
            onImport={() => void pick()}
            importDisabled={scanning || !ready}
            onClose={() => setView("project")}
          />
        ) : view === "presets" ? (
          <PresetsView photos={photos} initialId={selected} port={port} />
        ) : (
          <>
            {/* 中部内容 */}
            <main className="center">
              <Toolbar />
              <Banners />
              <div className="scroll">
                {!ready ? (
                  <div className="project-overview">
                    <section className="project-hero compact">
                      <div className="spinner" />
                      <h1>正在启动本地 AI 引擎…</h1>
                      <p>相薄概览已就绪，模型服务启动后即可导入照片。</p>
                    </section>
                  </div>
                ) : view === "project" || !hasProject ? (
                  <ProjectView />
                ) : view === "groups" ? (
                  <GroupsView />
                ) : view === "compare" ? (
                  <CompareView />
                ) : view === "timeline" ? (
                  <TimelineView />
                ) : filteredPhotos.length === 0 ? (
                  <div className="center pad">
                    <p className="muted">
                      {scanning ? "正在索引文件…" : "该分类下暂无照片。"}
                    </p>
                  </div>
                ) : (
                  <div className="grid">
                    {filteredPhotos.map((p) => (
                      <PhotoCard
                        key={p.id}
                        photo={p}
                        port={port}
                        active={selected === p.id}
                        inCompare={compareIds.includes(p.id)}
                        onSelect={() => setSelected(p.id)}
                        onPreview={() => openPreview(p.id)}
                        onAddCompare={() => addToCompare(p.id)}
                        onDelete={() => void deletePhotos([p.id])}
                      />
                    ))}
                  </div>
                )}
              </div>

              <div className="kbd-row">
                快捷键：<kbd>P</kbd> 精选 · <kbd>X</kbd> 废片 · <kbd>U</kbd>{" "}
                待定 · <kbd>←</kbd>
                <kbd>→</kbd> 切换照片 · 双击图片放大
              </div>
              {showWeightModal && <WeightModal />}

              {previewPhoto && <PreviewOverlay />}
            </main>

            {/* 右详情 */}
            <DetailPanel />
          </>
        )}
      </div>

      <footer className="statusbar">
        <span className="stext">
          {scanning
            ? job?.phase === "analyzing"
              ? `AI 分析中 ${job?.analyzed ?? 0} / ${job?.total ? Math.floor(job.total / 2) : 0}`
              : `快速导入中 ${job?.indexed ?? job?.done} / ${job?.total ? Math.floor(job.total / 2) : 0}`
            : aiAnalyzing
              ? `${analysisProgress?.label} ${analysisProgress?.percent}%`
              : scanned
                ? `就绪 · 共 ${total} 张`
                : ""}
        </span>
        <div className="ptrack">
          <div
            className="pfill"
            style={{
              width: `${scanning ? pct : (analysisProgress?.percent ?? 100)}%`,
            }}
          />
        </div>
        <span className="pct">
          {scanning
            ? `${pct}%`
            : aiAnalyzing
              ? `${analysisProgress?.percent}%`
              : ""}
        </span>
        <span className="grow" />
        <span
          className={`gpu-chip ${modelsStatus?.gpu?.supported ? "on" : "off"}`}
          title={
            modelsStatus?.gpu?.supported
              ? `GPU 模式：${modelsStatus.gpu.providers.join(" / ")}`
              : modelsStatus?.gpu?.notes?.join("；") ||
                "未检测到可用 GPU 深度模型模式"
          }
        >
          {modelsStatus?.gpu?.supported ? "GPU 可用" : "GPU 不支持"}
        </span>
        <button
          className={`deep-toggle ${modelsStatus?.deep_enabled ? "on" : ""}`}
          onClick={() => void toggleDeepModels()}
          disabled={deepModelBusy}
          title={
            modelsStatus?.deep_enabled
              ? "关闭深度模型增强"
              : "开启深度模型增强，会先检测 GPU 推理模式"
          }
        >
          {deepModelBusy
            ? "检测中…"
            : modelsStatus?.deep_enabled
              ? "深度模型已开"
              : "开启深度模型"}
        </button>
        <span className="mode">
          {modelsStatus?.deep_enabled ? "混合模型模式" : "CPU 纯算法"}
          {info?.caps.rawpy ? " · RAW 已启用" : ""}
        </span>
      </footer>

      {deepConfigOpen && (
        <div className="deep-modal" onClick={() => setDeepConfigOpen(false)}>
          <div className="deep-panel" onClick={(e) => e.stopPropagation()}>
            <div className="deep-head">
              <div>
                <h3>深度模型权重配置</h3>
                <p>配置各模型在深度分析中的占比，总权重必须为 100%。</p>
              </div>
              <button
                className="bclose"
                onClick={() => setDeepConfigOpen(false)}
              >
                ✕
              </button>
            </div>
            <div className="deep-total">
              <span>当前总权重</span>
              <b className={deepWeightTotal === 100 ? "ok" : "bad"}>
                {deepWeightTotal}%
              </b>
            </div>
            <div className="deep-weight-list">
              {deepConfigModels.map((m) => (
                <div className="deep-weight-row" key={m.name}>
                  <div className="deep-model-info">
                    <span>{m.doc_model}</span>
                    <em>{m.target}</em>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={100}
                    value={deepConfigDraft[m.name] ?? 0}
                    onChange={(e) =>
                      updateDeepWeight(m.name, Number(e.target.value))
                    }
                  />
                  <input
                    className="deep-num"
                    type="number"
                    min={0}
                    max={100}
                    value={deepConfigDraft[m.name] ?? 0}
                    onChange={(e) =>
                      updateDeepWeight(m.name, Number(e.target.value))
                    }
                  />
                  <span className="deep-percent">%</span>
                  <span className={`deep-ready ${m.available ? "on" : ""}`}>
                    {m.available ? "模型就绪" : "代理可用"}
                  </span>
                </div>
              ))}
            </div>
            <div className="deep-foot">
              <span>
                GPU：{modelsStatus?.gpu?.providers?.join(" / ") || "检测中"} ·{" "}
                {modelsStatus?.gpu?.supported ? "可开启" : "不支持"}
              </span>
              <button
                className="btn small"
                onClick={() => setDeepConfigOpen(false)}
              >
                取消
              </button>
              <button
                className="btn pri small"
                onClick={() => void confirmDeepConfig()}
                disabled={deepModelBusy || deepWeightTotal !== 100}
              >
                {deepModelBusy ? "开启中…" : "保存并开启"}
              </button>
            </div>
          </div>
        </div>
      )}

      {showScoringModal && <ScoringRulesModal />}

      {dragging && <div className="dropoverlay">松开以导入该文件夹</div>}
    </div>
  );
}
