// ScoringRulesModal（settings 切片）：设置 → 评分规则。
// 三大维度（技术 / 构图 / 审美）及其子类型权重可动态配置，保存后即时重算整库照片。

import { useEffect, useMemo, useState } from "react";
import type { ScoringRules } from "@pixpilot/contracts";
import { useAppStore } from "../../app/store";

const GROUPS = ["technical", "composition", "aesthetic"] as const;
type Group = (typeof GROUPS)[number];

function sum(g: Record<string, number>): number {
  return Object.values(g).reduce((a, b) => a + b, 0);
}

export function ScoringRulesModal(): React.JSX.Element {
  const { scoringRules, setShowScoringModal, saveScoringRules } = useAppStore();
  const [draft, setDraft] = useState<ScoringRules | null>(
    scoringRules?.rules ?? null,
  );
  const [saving, setSaving] = useState(false);

  // 异步拉到规则后填充草稿（打开弹框时 openScoringRules 才请求）
  useEffect(() => {
    if (scoringRules?.rules) setDraft(scoringRules.rules);
  }, [scoringRules]);

  const labels = scoringRules?.labels;
  const generalTotal = useMemo(
    () => (draft ? sum(draft.general) : 0),
    [draft],
  );

  function setGeneral(key: Group, value: number): void {
    setDraft((d) => (d ? { ...d, general: { ...d.general, [key]: value } } : d));
  }
  function setSub(group: Group, key: string, value: number): void {
    setDraft((d) =>
      d ? { ...d, [group]: { ...d[group], [key]: value } } : d,
    );
  }
  function resetDefaults(): void {
    if (scoringRules?.defaults) setDraft(scoringRules.defaults);
  }
  async function save(): Promise<void> {
    if (!draft) return;
    setSaving(true);
    await saveScoringRules(draft);
    setSaving(false);
  }

  return (
    <div className="modal-overlay" onClick={() => setShowScoringModal(false)}>
      <div
        className="wmodal srmodal"
        onClick={(e) => e.stopPropagation()}
      >
        <button className="modal-x" onClick={() => setShowScoringModal(false)}>
          ✕
        </button>
        <h3>评分规则</h3>
        <p className="wsub">
          配置技术质量、构图质量、审美质量三大维度的相对权重及各自子类型的细分权重；
          各组内部按比例归一化，保存后立即对当前相薄全部照片重算综合分与等级。
        </p>

        {!draft ? (
          <div className="sr-loading">规则加载中…</div>
        ) : (
          <>
            <div className="sr-body">
            {/* 三大维度相对权重 */}
            <div className="sr-section">
              <div className="sr-section-head">
                <b>三大维度权重</b>
                <span>合计 {generalTotal}（按比例归一化）</span>
              </div>
              {GROUPS.map((g) => (
                <div className="wrow" key={g}>
                  <label>{labels?.general?.[g] ?? g}</label>
                  <input
                    type="range"
                    min={0}
                    max={60}
                    step={1}
                    value={draft.general[g]}
                    onChange={(e) => setGeneral(g, Number(e.target.value))}
                  />
                  <b>
                    {generalTotal > 0
                      ? Math.round((draft.general[g] / generalTotal) * 100)
                      : 0}
                    %
                  </b>
                </div>
              ))}
            </div>

            {/* 各维度的子类型权重 */}
            {GROUPS.map((g) => {
              const grp = draft[g];
              const gtotal = sum(grp);
              return (
                <div className="sr-section" key={g}>
                  <div className="sr-section-head">
                    <b>{labels?.general?.[g] ?? g} · 子类型</b>
                    <span>合计 {gtotal}</span>
                  </div>
                  {Object.keys(grp).map((k) => (
                    <div className="wrow" key={k}>
                      <label>{labels?.[g]?.[k] ?? k}</label>
                      <input
                        type="range"
                        min={0}
                        max={50}
                        step={1}
                        value={grp[k]}
                        onChange={(e) => setSub(g, k, Number(e.target.value))}
                      />
                      <b>
                        {gtotal > 0 ? Math.round((grp[k] / gtotal) * 100) : 0}%
                      </b>
                    </div>
                  ))}
                </div>
              );
            })}
            </div>

            <div className="wacts">
              <button
                className="btn pri"
                onClick={() => void save()}
                disabled={saving || generalTotal <= 0}
              >
                {saving ? "重算中…" : "保存并立即生效"}
              </button>
              <button className="btn" onClick={resetDefaults} disabled={saving}>
                恢复默认
              </button>
              <button
                className="btn"
                onClick={() => setShowScoringModal(false)}
                disabled={saving}
              >
                取消
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
