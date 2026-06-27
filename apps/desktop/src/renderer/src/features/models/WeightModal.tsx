// WeightModal（models 切片）。从 AppShell 抽出，消费 AppStore。
// 设置 → 权重：顶部选择「权重类型」，默认显示默认权重；选「自定义评分权重」时下方显示自定义权重。

import { useState } from "react";
import { useAppStore } from "../../app/store";

const DEFAULT_WEIGHTS = {
  technical: 35,
  composition: 30,
  aesthetic: 20,
  specialized: 15,
} as const;

const LAYER_LABEL = {
  technical: "技术质量",
  composition: "构图质量",
  aesthetic: "审美质量",
  specialized: "专项层",
} as const;

const LAYERS = ["technical", "composition", "aesthetic", "specialized"] as const;

export function WeightModal(): React.JSX.Element {
  const {
    modelsStatus,
    setShowWeightModal,
    customWeights,
    setCustomWeights,
    applyWeights,
    weightMode,
  } = useAppStore();
  // 权重类型：默认显示默认权重，可切到自定义评分权重；初始跟随当前已应用的模式。
  const [weightType, setWeightType] = useState<"default" | "custom">(weightMode);
  const deepOn = !!modelsStatus?.deep_enabled;

  return (
    <div className="modal-overlay" onClick={() => setShowWeightModal(false)}>
      <div className="wmodal" onClick={(e) => e.stopPropagation()}>
        <button className="modal-x" onClick={() => setShowWeightModal(false)}>
          ✕
        </button>
        <h3>评分权重</h3>

        <div className="wrow wtype">
          <label>权重类型</label>
          <select
            className="tselect"
            value={weightType}
            onChange={(e) =>
              setWeightType(e.target.value as "default" | "custom")
            }
          >
            <option value="default">默认权重</option>
            <option value="custom">自定义评分权重</option>
          </select>
        </div>

        {weightType === "default" ? (
          <>
            <p className="wsub">
              默认权重为评分明细 V2.0
              的推荐配比，适用于大多数场景；如需调整请切换为「自定义评分权重」。
            </p>
            {LAYERS.map((key) => (
              <div className="wrow wrow-readonly" key={key}>
                <label>{LAYER_LABEL[key]}</label>
                <div className="wbar">
                  <span
                    className="wbar-fill"
                    style={{ width: `${(DEFAULT_WEIGHTS[key] / 60) * 100}%` }}
                  />
                </div>
                <b>{DEFAULT_WEIGHTS[key]}%</b>
              </div>
            ))}
            <div className="wtotal">
              当前合计{" "}
              {DEFAULT_WEIGHTS.technical +
                DEFAULT_WEIGHTS.composition +
                DEFAULT_WEIGHTS.aesthetic +
                (deepOn ? DEFAULT_WEIGHTS.specialized : 0)}
              %（专项层{deepOn ? "已接入深度模型" : "需开启深度模型"}）
            </div>
            <div className="wacts">
              <button
                className="btn pri"
                onClick={() => void applyWeights(true)}
              >
                应用默认权重
              </button>
              <button className="btn" onClick={() => setShowWeightModal(false)}>
                取消
              </button>
            </div>
          </>
        ) : (
          <>
            <p className="wsub">
              在评分明细 V2.0
              基础上调整各层权重，应用后重算所有照片的综合分与等级；深度模型开启时专项层参与计算。
            </p>
            {LAYERS.map((key) => (
              <div className="wrow" key={key}>
                <label>{LAYER_LABEL[key]}</label>
                <input
                  type="range"
                  min={0}
                  max={60}
                  step={5}
                  value={customWeights[key]}
                  disabled={key === "specialized" && !deepOn}
                  onChange={(e) =>
                    setCustomWeights((w) => ({
                      ...w,
                      [key]: Number(e.target.value),
                    }))
                  }
                />
                <b>
                  {customWeights[key]}%
                  {key === "specialized" && !deepOn ? " 置灰" : ""}
                </b>
              </div>
            ))}
            <div className="wtotal">
              当前合计{" "}
              {customWeights.technical +
                customWeights.composition +
                customWeights.aesthetic +
                (deepOn ? customWeights.specialized : 0)}
              %（专项层{deepOn ? "已接入深度模型" : "需开启深度模型"}）
            </div>
            <div className="wsoft">
              <span className="wsoft-title">深度软维度</span>
              <span className="wsoft-tags">
                <em>情绪</em>
                <em>叙事</em>
                <em>决定性瞬间</em>
              </span>
              <span className="wsoft-note">
                {deepOn
                  ? "CLIP 零样本评分，按门类自动加权并入综合分（约 12%），无需手动调整"
                  : "开启深度模型后按门类自动并入综合分"}
              </span>
            </div>
            <div className="wacts">
              <button
                className="btn pri"
                onClick={() => void applyWeights(false)}
              >
                应用并重算
              </button>
              <button
                className="btn"
                onClick={() => setCustomWeights({ ...DEFAULT_WEIGHTS })}
              >
                恢复 V2.0 默认值
              </button>
              <button className="btn" onClick={() => setShowWeightModal(false)}>
                取消
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
