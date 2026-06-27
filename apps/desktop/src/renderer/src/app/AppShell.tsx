// 应用外壳：渲染整体布局与各视图（消费 AppStore）。后续把视图切到 features/。
import EditorView from "./EditorView";
import { PhotoCard } from "../features/library/PhotoCard";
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
    photos,
    job,
    dragging,
    setDragging,
    view,
    setView,
    compareIds,
    selected,
    setSelected,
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
    deepWeightTotal,
    updateDeepWeight,
    confirmDeepConfig,
    onDrop,
    pick,
    search,
    setSearch,
    gridColumns,
    filteredPhotos,
    openPreview,
    ready,
    port,
    pct,
    scanning,
    aiAnalyzing,
    previewPhoto,
    hasProject,
  } = useAppStore();
  const detailVisible = selected != null;
  const progressOverlayVisible = scanning || aiAnalyzing;
  const progressPercent = scanning ? pct : (analysisProgress?.percent ?? 0);
  const progressLabel = scanning
    ? job?.phase === "analyzing"
      ? "AI 分析中"
      : "导入图片中"
    : analysisProgress?.label || "处理中";
  const progressDetail = scanning
    ? job?.phase === "analyzing"
      ? `${job?.analyzed ?? 0} / ${job?.total || job?.total_found || 0}`
      : `${job?.indexed ?? job?.done ?? 0} / ${job?.total_found || job?.total || 0}`
    : `${analysisProgress?.percent ?? 0}%`;

  return (
    <div
      className={`shell ${
        view === "editor"
          ? "editor-mode"
          : view === "presets"
            ? "presets-mode"
            : detailVisible
              ? "detail-open"
              : "detail-closed"
      }`}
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
          <section className="content-area">
            <div className="content-top">
              <Toolbar />
            </div>
            <main className="center">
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
                  <div
                    className="grid"
                    style={{
                      gridTemplateColumns: `repeat(${gridColumns}, minmax(0, 1fr))`,
                    }}
                  >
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

              {showWeightModal && <WeightModal />}

              {previewPhoto && <PreviewOverlay />}
            </main>

            {/* 右详情 */}
            {detailVisible && <DetailPanel />}
          </section>
        )}
      </div>

      {progressOverlayVisible && (
        <div className="work-overlay">
          <div className="work-panel">
            <div className="work-spinner" />
            <div className="work-copy">
              <b>{progressLabel}</b>
              <span>{progressDetail}</span>
            </div>
            <div className="work-track">
              <i style={{ width: `${Math.max(0, Math.min(100, progressPercent))}%` }} />
            </div>
            <em>{progressPercent}%</em>
          </div>
        </div>
      )}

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
