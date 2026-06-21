// Toolbar（shell 切片）。从 AppShell 抽出，消费 AppStore。
import type { SortBy } from '../../shared/viewTypes'
import { useAppStore } from '../../app/store'

export function Toolbar(): React.JSX.Element {
  const {
    view,
    setView,
    albumNavOpen,
    filter,
    sortBy,
    setSortBy,
    groups,
    compareIds,
    prefTraining,
    prefActive,
    weightMode,
    setShowWeightModal,
    enterCompare,
    togglePreference,
    exportCurrent,
    applyWeights,
    openGroups,
    pick,
    scanned,
    total,
    hasProject,
  } = useAppStore()

  return (
          <div className="toolbar">
            {!albumNavOpen && (
              <div className="seg">
                <span className={view === 'groups' ? 'on' : ''} onClick={openGroups}>
                  相似组
                </span>
                <span className={view === 'all' ? 'on' : ''} onClick={() => setView('all')}>
                  网格
                </span>
                <span
                  className={view === 'compare' ? 'on' : ''}
                  onClick={() => {
                    if (compareIds.length === 0 && groups.length > 0) {
                      const first = groups[0]
                      enterCompare(
                        first.members.map((m) => m.id),
                        `相似组 #${String(first.id).padStart(3, '0')}`
                      )
                    } else {
                      setView('compare')
                    }
                  }}
                >
                  对比
                </span>
              </div>
            )}
            {!albumNavOpen && <span className="grow" />}
            <span className="tlabel">排序</span>
            <select
              className="tselect"
              value={sortBy}
              disabled={!hasProject}
              onChange={(e) => setSortBy(e.target.value as SortBy)}
            >
              <option value="total">综合评分</option>
              <option value="shot">拍摄时间</option>
              <option value="like">偏好度（为你推荐）</option>
            </select>
            <button
              className={`btn small ${prefActive ? 'on' : ''}`}
              onClick={togglePreference}
              disabled={prefTraining || !scanned}
              title="用你的收藏/精选/废弃行为学习选片偏好；再次点击取消，切回综合评分"
            >
              {prefTraining ? '学习中…' : prefActive ? '偏好推荐中 ✓' : '学习我的偏好'}
            </button>
            <span className="tlabel">权重</span>
            <select
              className="tselect"
              value={weightMode}
              disabled={!hasProject}
              onClick={() => {
                if (weightMode === 'custom') setShowWeightModal(true)
              }}
              onChange={(e) => {
                if (e.target.value === 'custom') setShowWeightModal(true)
                else void applyWeights(true)
              }}
              title="默认权重为评分明细 V2.0，可切换自定义权重配置"
            >
              <option value="default">默认权重 V2.0</option>
              <option value="custom">自定义权重…</option>
            </select>
            {view === 'all' && (filter === 'pick' || filter === 'fav') && (
              <button className="btn small" onClick={() => void exportCurrent()}>
                导出{filter === 'pick' ? '精选推荐' : '已收藏'}
              </button>
            )}
          </div>
  )
}
