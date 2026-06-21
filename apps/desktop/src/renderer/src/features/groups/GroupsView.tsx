// GroupsView（groups 切片）。从 AppShell 抽出，消费 AppStore。
import { fmtShot, fmtSpan } from '../../shared/format'
import { useAppStore } from '../../app/store'

export function GroupsView(): React.JSX.Element {
  const {
    groups,
    clustering,
    selected,
    setSelected,
    toggleGroupRecommendation,
    toggleGroupReject,
    enterCompare,
    pick,
    openPreview,
    port,
    total,
  } = useAppStore()

  return (
              clustering ? (
                <div className="center pad">
                  <div className="spinner" />
                  <p>正在分析相似 / 连拍照片并评分…</p>
                </div>
              ) : groups.length === 0 ? (
                <div className="center pad">
                  <p className="muted">未发现相似或连拍照片，全部为独立画面。</p>
                </div>
              ) : (
                <div className="glist">
                  {groups.map((g) => {
                    const rep = g.members.find((m) => m.id === g.rep_photo_id)
                    return (
                      <section className="gcard" key={g.id}>
                        <div
                          className={`grep ${selected === g.rep_photo_id ? 'sel' : ''}`}
                          onClick={() => setSelected(g.rep_photo_id)}
                          onDoubleClick={() => openPreview(g.rep_photo_id)}
                        >
                          <img
                            src={`http://127.0.0.1:${port}/thumb/${g.rep_photo_id}`}
                            loading="lazy"
                            alt="代表照片"
                          />
                          <span className="gbadge">{g.size} 张</span>
                          <span className="gtag">AI 推荐</span>
                        </div>
                        <div className="gbody">
                          <div className="grow1">
                            <span className="gtitle">
                              相似组 #{String(g.id).padStart(3, '0')} · {g.size} 张
                            </span>
                            {rep?.total != null && (
                              <span className="score">综合 {Math.round(rep.total)}</span>
                            )}
                            <span className="gsub">
                              {fmtShot(g.shot_at)} · 跨度 {fmtSpan(g.span_seconds)}
                            </span>
                          </div>
                          <div className="reason">
                            推荐理由：该张综合质量分组内最高（当前由清晰度 + 曝光评定）
                          </div>
                          <div className="gstrip">
                            {g.members.map((m) => (
                              <figure
                                className={`gmini ${m.status} ${m.id === g.rep_photo_id ? 'best' : ''} ${selected === m.id ? 'sel' : ''}`}
                                key={m.id}
                                title={`${m.filename}${m.total != null ? ` · 综合 ${Math.round(m.total)}` : ''}`}
                                onClick={() => setSelected(m.id)}
                                onDoubleClick={() => openPreview(m.id)}
                              >
                                {m.thumb_ok ? (
                                  <img
                                    src={`http://127.0.0.1:${port}/thumb/${m.id}`}
                                    loading="lazy"
                                    alt={m.filename}
                                  />
                                ) : (
                                  <div className="gmininothumb" />
                                )}
                                {m.total != null && (
                                  <span className="gminiscore">{Math.round(m.total)}</span>
                                )}
                              </figure>
                            ))}
                          </div>
                        </div>
                        <div className="gacts">
                          <button
                            className={`btn xs ${rep?.status === 'pick' ? 'pri' : ''}`}
                            onClick={() => toggleGroupRecommendation(g)}
                          >
                            {rep?.status === 'pick' ? '取消推荐' : 'P · 采用推荐'}
                          </button>
                          <button
                            className="btn xs"
                            onClick={() =>
                              enterCompare(
                                g.members.map((m) => m.id),
                                `相似组 #${String(g.id).padStart(3, '0')}`
                              )
                            }
                          >
                            展开对比
                          </button>
                          <button
                            className={`btn xs rej ${g.members.every((m) => m.status === 'reject') ? 'onrej' : ''}`}
                            onClick={() => toggleGroupReject(g)}
                          >
                            {g.members.every((m) => m.status === 'reject') ? '取消废弃' : 'X · 整组废弃'}
                          </button>
                        </div>
                      </section>
                    )
                  })}
                </div>
              )
  )
}
