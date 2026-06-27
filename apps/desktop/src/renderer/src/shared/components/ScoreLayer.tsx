export function ScoreLayer({
  title,
  score,
  dims,
}: {
  title: string;
  score: number;
  dims: Array<[string, number | null]>;
}): React.JSX.Element {
  return (
    <div className="slayer">
      <div className="slayer-head">
        <span className="slayer-name">{title}</span>
        <span className="slayer-score">{Math.round(score)}</span>
      </div>
      {dims.map(([label, v]) => (
        <div className="sdim" key={label}>
          <span className="sdim-l">{label}</span>
          {v == null ? (
            <em className="sdim-pend">待接入</em>
          ) : (
            <>
              <span className="sdim-bar">
                <span
                  className="sdim-fill"
                  style={{ width: `${Math.max(0, Math.min(100, v))}%` }}
                />
              </span>
              <b className="sdim-v">{Math.round(v)}</b>
            </>
          )}
        </div>
      ))}
    </div>
  );
}
