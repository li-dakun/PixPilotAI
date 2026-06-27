// 照片网格单元（library 切片）。从 App.tsx 的网格 .map 抽出，纯展示 + 回调 props。
import type { PhotoDto } from "@pixpilot/contracts";
import { STATUS_LABEL } from "../../shared/constants";

export function PhotoCard({
  photo: p,
  port,
  active,
  inCompare,
  onSelect,
  onPreview,
  onAddCompare,
  onDelete,
}: {
  photo: PhotoDto;
  port: number;
  active: boolean;
  inCompare: boolean;
  onSelect: () => void;
  onPreview: () => void;
  onAddCompare: () => void;
  onDelete: () => void;
}): React.JSX.Element {
  return (
    <figure
      className={`cell ${active ? "sel" : ""}`}
      onClick={onSelect}
      onDoubleClick={onPreview}
      onContextMenu={(e) => {
        e.preventDefault();
        onSelect();
        void window.api.showPhotoContextMenu(p.path);
      }}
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
            <span className={`ptag ${p.status}`}>{STATUS_LABEL[p.status]}</span>
          )}
          {Boolean(p.favorite) && <span className="ptag fav">已收藏</span>}
        </div>
        {p.total != null && (
          <span className="sbadge">{Math.round(p.total)}</span>
        )}
        <button
          className={`addcmp ${inCompare ? "on" : ""}`}
          title={inCompare ? "已加入对比" : "加入对比"}
          onClick={(e) => {
            e.stopPropagation();
            onAddCompare();
          }}
        >
          ⇄
        </button>
        <button
          className="celldel"
          title="删除照片及原始文件"
          onClick={(e) => {
            e.stopPropagation();
            onDelete();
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
  );
}
