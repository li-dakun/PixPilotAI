// 渲染层格式化工具（从 App.tsx 抽出）。

export function fmtShot(s: string | null): string {
  if (!s) return "";
  return s.slice(0, 19).replace(/^(\d{4}):(\d{2}):(\d{2})/, "$1-$2-$3");
}

export function fmtSpan(sec: number): string {
  if (sec <= 0) return "同一时刻";
  if (sec < 60) return `${sec} 秒内`;
  const m = Math.round(sec / 60);
  return m < 60 ? `${m} 分钟内` : `${Math.round(m / 60)} 小时内`;
}

export function basename(p: string): string {
  return p.split(/[\\/]/).filter(Boolean).pop() || p;
}

export function fmtDate(epoch: number): string {
  const d = new Date(epoch * 1000);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

export function fmtTimeRange(start: string, end: string): string {
  const s = fmtShot(start).slice(0, 16);
  const e = fmtShot(end).slice(11, 16);
  return s.slice(11) === e ? s : `${s} → ${e}`;
}

export function imageUrl(
  port: number,
  kind: "thumb" | "original",
  id: number,
): string {
  return `http://127.0.0.1:${port}/${kind}/${id}`;
}
