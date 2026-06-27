export function NavItem({
  color,
  label,
  count,
  hint,
  active,
  disabled,
  analyzing,
  onClick,
  onAnalyze,
}: {
  color: string;
  label: string;
  count?: number;
  hint?: string;
  active?: boolean;
  disabled?: boolean;
  analyzing?: boolean;
  onClick?: () => void;
  onAnalyze?: () => void;
}): React.JSX.Element {
  return (
    <button
      className={`nav-item ${active ? "active" : ""} ${disabled ? "disabled" : ""}`}
      onClick={disabled ? undefined : onClick}
      title={hint}
    >
      <span className="ico" style={{ background: color }} />
      <span className="nlabel">{label}</span>
      {count != null && <span className="cnt">{count.toLocaleString()}</span>}
      {hint && <span className="hint">{hint}</span>}
      {onAnalyze && (
        <span
          className={`nav-ai ${analyzing ? "running" : ""}`}
          title="二次 AI 分析"
          onClick={(e) => {
            e.stopPropagation();
            if (!analyzing) onAnalyze();
          }}
        >
          {analyzing ? "…" : "AI"}
        </span>
      )}
    </button>
  );
}
