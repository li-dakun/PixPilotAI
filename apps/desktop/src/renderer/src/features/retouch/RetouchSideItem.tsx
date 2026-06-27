// 修图侧栏照片项（retouch 切片）。从 App.tsx 的 retouch-side .map 抽出。
import type { PhotoDto } from "@pixpilot/contracts";
import { imageUrl } from "../../shared/format";

export function RetouchSideItem({
  photo: p,
  port,
  active,
  onSelect,
  onPreview,
}: {
  photo: PhotoDto;
  port: number;
  active: boolean;
  onSelect: () => void;
  onPreview: () => void;
}): React.JSX.Element {
  const badge = p.favorite ? "已收藏" : "精选推荐";
  return (
    <button
      className={`retouch-side-card ${active ? "on" : ""}`}
      onClick={onSelect}
      onDoubleClick={onPreview}
    >
      <div className="retouch-side-thumb">
        {p.thumb_ok ? (
          <img
            src={imageUrl(port, "thumb", p.id)}
            loading="lazy"
            alt={p.filename}
          />
        ) : (
          <div className="retouch-side-nothumb">{p.ext.toUpperCase()}</div>
        )}
        <span className="retouch-side-badge">{badge}</span>
        {p.total != null && (
          <span className="retouch-side-score">{Math.round(p.total)}</span>
        )}
      </div>
    </button>
  );
}
