// Banners（shell 切片）。从 AppShell 抽出，消费 AppStore。

import { useAppStore } from '../../app/store'

export function Banners(): React.JSX.Element {
  const {
    error,
    setError,
    setView,
    setFilter,
    setSortBy,
    cluster,
    prefResult,
    setPrefResult,
    rejectBannerHidden,
    setRejectBannerHidden,
    exportMsg,
    setExportMsg,
    rejectStats,
    total,
  } = useAppStore()

  return (
  <>

          {prefResult &&
            (prefResult.ok ? (
              <div
                className="banner pref clickable"
                onClick={() => {
                  setView('all')
                  setSortBy('like')
                }}
              >
                <span>
                  偏好学习：{prefResult.insights}（样本 正 {prefResult.positive} / 负{' '}
                  {prefResult.negative}，拟合 {Math.round((prefResult.accuracy ?? 0) * 100)}%）
                </span>
                <button
                  className="blink"
                  onClick={(e) => {
                    e.stopPropagation()
                    setView('all')
                    setSortBy('like')
                  }}
                >
                  为你推荐 →
                </button>
                <button
                  className="bclose"
                  onClick={(e) => {
                    e.stopPropagation()
                    setPrefResult(null)
                  }}
                >
                  ✕
                </button>
              </div>
            ) : (
              <div className="banner warn">
                <span>
                  偏好学习需要更多样本：当前正 {prefResult.positive} / 负 {prefResult.negative}，各需 ≥{' '}
                  {prefResult.min}。多收藏/精选喜欢的、废弃不要的，再点学习。
                </span>
                <button className="bclose" onClick={() => setPrefResult(null)}>
                  ✕
                </button>
              </div>
            ))}

          {exportMsg && (
            <div className="banner pref">
              <span>{exportMsg}</span>
              <button className="bclose" onClick={() => setExportMsg(null)}>
                ✕
              </button>
            </div>
          )}

          {error && (
            <div className="banner error">
              <span>{error}</span>
              <button className="bclose" onClick={() => setError(null)}>
                ✕
              </button>
            </div>
          )}
          {cluster && rejectStats.total > 0 && !rejectBannerHidden && (
            <div
              className="banner warn clickable"
              onClick={() => {
                setView('all')
                setFilter('reject')
              }}
            >
              <span>
                本批自动检出疑似废片 {rejectStats.total} 张：模糊 {rejectStats.blur} · 曝光问题{' '}
                {rejectStats.expo}（仅标记，不会删除）
              </span>
              <button
                className="blink"
                onClick={(e) => {
                  e.stopPropagation()
                  setView('all')
                  setFilter('reject')
                }}
              >
                查看废片 →
              </button>
              <button
                className="bclose"
                onClick={(e) => {
                  e.stopPropagation()
                  setRejectBannerHidden(true)
                }}
              >
                ✕
              </button>
            </div>
          )}

  </>
  )
}
