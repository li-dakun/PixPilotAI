export function ScoreBar({
  label,
  value,
  pending,
}: {
  label: string;
  value?: number | null;
  pending?: boolean;
}): React.JSX.Element {
  if (pending) {
    return (
      <div className="bar-row">
        <label>{label}</label>
        <span className="track" />
        <em className="pending">待接入</em>
      </div>
    );
  }
  const v = value ?? 0;
  return (
    <div className="bar-row">
      <label>{label}</label>
      <span className="track">
        <span
          className="fill"
          style={{ width: `${Math.max(0, Math.min(100, v))}%` }}
        />
      </span>
      <b>{Math.round(v)}</b>
    </div>
  );
}
