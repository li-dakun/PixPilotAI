// WeightModal（models 切片）。从 AppShell 抽出，消费 AppStore。

import { useAppStore } from '../../app/store'

export function WeightModal(): React.JSX.Element {
  const {
    modelsStatus,
    setShowWeightModal,
    customWeights,
    setCustomWeights,
    applyWeights,
  } = useAppStore()

  return (
            <div className="modal-overlay" onClick={() => setShowWeightModal(false)}>
              <div className="wmodal" onClick={(e) => e.stopPropagation()}>
                <button className="modal-x" onClick={() => setShowWeightModal(false)}>
                  ✕
                </button>
                <h3>自定义评分权重</h3>
                <p className="wsub">
                  在评分明细 V2.0 基础上调整各层权重，应用后重算所有照片的综合分与等级；深度模型开启时专项层参与计算。
                </p>
                {(['technical', 'composition', 'aesthetic', 'specialized'] as const).map((key) => (
                  <div className="wrow" key={key}>
                    <label>
                      {
                        {
                          technical: '技术质量',
                          composition: '构图质量',
                          aesthetic: '审美质量',
                          specialized: '专项层'
                        }[key]
                      }
                    </label>
                    <input
                      type="range"
                      min={0}
                      max={60}
                      step={5}
                      value={customWeights[key]}
                      disabled={key === 'specialized' && !modelsStatus?.deep_enabled}
                      onChange={(e) =>
                        setCustomWeights((w) => ({ ...w, [key]: Number(e.target.value) }))
                      }
                    />
                    <b>
                      {customWeights[key]}%
                      {key === 'specialized' && !modelsStatus?.deep_enabled ? ' 置灰' : ''}
                    </b>
                  </div>
                ))}
                <div className="wtotal">
                  当前合计{' '}
                  {customWeights.technical +
                    customWeights.composition +
                    customWeights.aesthetic +
                    (modelsStatus?.deep_enabled ? customWeights.specialized : 0)}
                  %（专项层{modelsStatus?.deep_enabled ? '已接入深度模型' : '需开启深度模型'}）
                </div>
                <div className="wacts">
                  <button className="btn pri" onClick={() => void applyWeights(false)}>
                    应用并重算
                  </button>
                  <button
                    className="btn"
                    onClick={() =>
                      setCustomWeights({
                        technical: 35,
                        composition: 30,
                        aesthetic: 20,
                        specialized: 15
                      })
                    }
                  >
                    恢复 V2.0 默认值
                  </button>
                  <button className="btn" onClick={() => setShowWeightModal(false)}>
                    取消
                  </button>
                </div>
              </div>
            </div>
  )
}
