export function AlbumNavItem({
  color,
  label,
  count,
  active,
  onClick,
  analyzing,
  onAnalyze,
  onDelete,
}: {
  color: string;
  label: string;
  count: number;
  active?: boolean;
  onClick: () => void;
  analyzing?: boolean;
  onAnalyze?: () => void;
  onDelete: () => void;
}): React.JSX.Element {
  return (
    <div className={`album-nav ${active ? "active" : ""}`}>
      <button className="album-main" onClick={onClick} title={label}>
        <span className="ico" style={{ background: color }} />
        <span className="nlabel">{label}</span>
        <span className="cnt">{count.toLocaleString()}</span>
      </button>
      {onAnalyze && (
        <button
          className={`album-ai ${analyzing ? "running" : ""}`}
          title="二次 AI 分析"
          onClick={(e) => {
            e.stopPropagation();
            if (!analyzing) onAnalyze();
          }}
        >
          {analyzing ? "…" : "AI"}
        </button>
      )}
      <button
        className="album-del"
        title="删除相薄"
        onClick={(e) => {
          e.stopPropagation();
          onDelete();
        }}
      >
        ×
      </button>
    </div>
  );
}
