// ProjectView（project 切片）。从 AppShell 抽出，消费 AppStore。
import { STATUS_LABEL } from "../../shared/constants";
import { useAppStore } from "../../app/store";

export function ProjectView(): React.JSX.Element {
  const {
    root,
    setView,
    setAlbumNavOpen,
    setSelectionNavOpen,
    setFilter,
    counts,
    selected,
    setSelected,
    pick,
    projectPhotos,
    deletePhotos,
    openPreview,
    port,
    scanning,
    total,
    analyzedTotal,
    favoriteTotal,
    gridColumns,
  } = useAppStore();

  return (
    <div className="project-overview">
      <div className="overview-cards">
        <div className="overview-card">
          <i className="overview-mark total" />
          <span>总照片</span>
          <b>{total.toLocaleString()}</b>
        </div>
        <div className="overview-card">
          <i className="overview-mark analyzed" />
          <span>已分析</span>
          <b>{analyzedTotal.toLocaleString()}</b>
        </div>
        <button
          className="overview-card clickable"
          onClick={() => {
            setSelectionNavOpen(true);
            setAlbumNavOpen(false);
            setView("all");
            setFilter("pick");
          }}
        >
          <i className="overview-mark pick" />
          <span>精选推荐</span>
          <b>{(counts.pick ?? 0).toLocaleString()}</b>
        </button>
        <button
          className="overview-card clickable"
          onClick={() => {
            setSelectionNavOpen(true);
            setAlbumNavOpen(false);
            setView("all");
            setFilter("fav");
          }}
        >
          <i className="overview-mark favorite" />
          <span>已收藏</span>
          <b>{favoriteTotal.toLocaleString()}</b>
        </button>
      </div>
      {!root ? (
        <div className="center pad">
          <p className="muted">点击左侧加号导入相薄文件。</p>
        </div>
      ) : projectPhotos.length === 0 ? (
        <div className="center pad">
          <p className="muted">
            {scanning ? "正在索引文件…" : "当前相薄暂无图片。"}
          </p>
        </div>
      ) : (
        <div
          className="grid overview-grid"
          style={{
            gridTemplateColumns: `repeat(${gridColumns}, minmax(0, 1fr))`,
          }}
        >
          {projectPhotos.map((p) => (
            <figure
              className={`cell ${selected === p.id ? "sel" : ""}`}
              key={p.id}
              onClick={() => setSelected(p.id)}
              onDoubleClick={() => openPreview(p.id)}
            >
              <div className="cellimg">
                {p.thumb_ok ? (
                  <img
                    src={`http://127.0.0.1:${port}/thumb/${p.id}`}
                    loading="lazy"
                    decoding="async"
                    alt={p.filename}
                  />
                ) : (
                  <div className="nothumb">{p.ext.toUpperCase()}</div>
                )}
                <div className="ptags">
                  {p.status !== "none" && (
                    <span className={`ptag ${p.status}`}>
                      {STATUS_LABEL[p.status]}
                    </span>
                  )}
                  {Boolean(p.favorite) && (
                    <span className="ptag fav">已收藏</span>
                  )}
                </div>
                {p.total != null && (
                  <span className="sbadge">{Math.round(p.total)}</span>
                )}
                <button
                  className="celldel"
                  title="删除照片及原始文件"
                  onClick={(e) => {
                    e.stopPropagation();
                    void deletePhotos([p.id]);
                  }}
                >
                  <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden>
                    <path
                      fill="currentColor"
                      d="M9 3h6l1 2h4v2H4V5h4l1-2zm-3 6h12l-1 11a2 2 0 0 1-2 2H9a2 2 0 0 1-2-2L6 9zm4 2v8h2v-8h-2zm4 0v8h2v-8h-2z"
                    />
                  </svg>
                </button>
              </div>
              <figcaption>
                <span className="fn" title={p.path}>
                  {p.filename}
                </span>
              </figcaption>
            </figure>
          ))}
        </div>
      )}
    </div>
  );
}
