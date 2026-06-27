// Toolbar（shell 切片）。从 AppShell 抽出，消费 AppStore。
import type { SortBy } from "../../shared/viewTypes";
import { useAppStore } from "../../app/store";

export function Toolbar(): React.JSX.Element {
  const {
    view,
    setView,
    albumNavOpen,
    filter,
    sortBy,
    setSortBy,
    gridColumns,
    setGridColumns,
    groups,
    compareIds,
    prefTraining,
    prefActive,
    enterCompare,
    togglePreference,
    exportCurrent,
    openGroups,
    scanned,
    hasProject,
    info,
    modelsStatus,
    deepModelBusy,
    toggleDeepModels,
  } = useAppStore();
  const showGridSizeControl = view === "all" || view === "project";

  return (
    <div className="toolbar">
      {!albumNavOpen && (
        <div className="seg">
          <span className={view === "groups" ? "on" : ""} onClick={openGroups}>
            相似组
          </span>
          <span
            className={view === "all" ? "on" : ""}
            onClick={() => setView("all")}
          >
            网格
          </span>
          <span
            className={view === "compare" ? "on" : ""}
            onClick={() => {
              if (compareIds.length === 0 && groups.length > 0) {
                const first = groups[0];
                enterCompare(
                  first.members.map((m) => m.id),
                  `相似组 #${String(first.id).padStart(3, "0")}`,
                );
              } else {
                setView("compare");
              }
            }}
          >
            对比
          </span>
        </div>
      )}
      {!albumNavOpen && <span className="grow" />}
      <span className="tlabel">排序</span>
      <select
        className="tselect"
        value={sortBy}
        disabled={!hasProject}
        onChange={(e) => setSortBy(e.target.value as SortBy)}
      >
        <option value="total">综合评分</option>
        <option value="shot">拍摄时间</option>
        <option value="like">偏好度（为你推荐）</option>
      </select>
      {showGridSizeControl && (
        <label className="grid-size-control" title="调整每行并排展示的照片数量">
          <span className="grid-size-icon" aria-hidden="true">
            <i />
            <i />
            <i />
            <i />
          </span>
          <input
            type="range"
            min="2"
            max="6"
            step="1"
            value={gridColumns}
            disabled={!hasProject}
            aria-label="每行照片数量"
            onChange={(e) => setGridColumns(Number(e.target.value))}
          />
          <span className="grid-size-value">{gridColumns}</span>
        </label>
      )}
      <button
        className={`btn small ${prefActive ? "on" : ""}`}
        onClick={togglePreference}
        disabled={prefTraining || !scanned}
        title="用你的收藏/精选/废弃行为学习选片偏好；再次点击取消，切回综合评分"
      >
        {prefTraining
          ? "学习中…"
          : prefActive
            ? "偏好推荐中 ✓"
            : "学习我的偏好"}
      </button>
      {view === "all" && (filter === "pick" || filter === "fav") && (
        <button className="btn small" onClick={() => void exportCurrent()}>
          导出{filter === "pick" ? "精选推荐" : "已收藏"}
        </button>
      )}
      <span className="grow" />
      <div className="top-system">
        <span
          className="gpu-chip on"
          title={
            modelsStatus?.gpu?.supported
              ? `GPU 模式：${modelsStatus.gpu.providers.join(" / ")}`
              : modelsStatus?.gpu?.notes?.join("；") ||
                "未检测到可用 GPU 深度模型模式"
          }
        >
          CPU 可用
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
            ? "检测中..."
            : modelsStatus?.deep_enabled
              ? "深度模型已开"
              : "开启深度模型"}
        </button>
        <span className="mode">
          {modelsStatus?.deep_enabled ? "混合模型模式" : "CPU 纯算法"}
          {info?.caps.rawpy ? " · RAW 已启用" : ""}
        </span>
      </div>
    </div>
  );
}
