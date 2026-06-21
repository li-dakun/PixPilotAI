// CompareView（compare 切片）。从 AppShell 抽出，消费 AppStore。

import { useAppStore } from '../../app/store'

export function CompareView(): React.JSX.Element {
  const {
    photos,
    setView,
    groups,
    compareSource,
    compareMode,
    compareZoom,
    setCompareZoom,
    duel,
    selected,
    setSelected,
    toggleStatus,
    comparePhotos,
    startDuel,
    switchCompareMode,
    pickDuelWinner,
    pick,
    openPreview,
    port,
    total,
  } = useAppStore()

  return (
              <>
                <div className="cmpbar">
                  <span className="cmptitle">
                    对比{compareSource ? ` · ${compareSource}` : ''} · {comparePhotos.length} 张
                  </span>
                  <div className="seg sm">
                    <span
                      className={compareMode === 'side' ? 'on' : ''}
                      onClick={() => switchCompareMode('side')}
                    >
                      并排对比
                    </span>
                    <span
                      className={compareMode === 'duel' ? 'on' : ''}
                      onClick={() => switchCompareMode('duel')}
                    >
                      擂台 PK
                    </span>
                  </div>
                  {compareMode === 'side' && (
                    <button
                      className={`btn xs ${compareZoom ? 'on' : ''}`}
                      onClick={() => setCompareZoom((v) => !v)}
                    >
                      100% 对焦检查
                    </button>
                  )}
                  <span className="grow" />
                  <button
                    className="btn xs"
                    onClick={() => {
                      setView(groups.length ? 'groups' : 'all')
                      setCompareZoom(false)
                    }}
                  >
                    退出对比
                  </button>
                </div>
                {comparePhotos.length === 0 ? (
                  <div className="center pad">
                    <p className="muted">没有可对比的照片。可在相似组展开对比，或从网格加入对比。</p>
                  </div>
                ) : compareMode === 'duel' ? (
                  (() => {
                    const winnerId = duel?.winner ?? duel?.champ ?? null
                    const winner = winnerId == null ? null : photos.find((p) => p.id === winnerId)
                    const champ = duel?.champ == null ? null : photos.find((p) => p.id === duel.champ)
                    const challenger =
                      duel?.challenger == null ? null : photos.find((p) => p.id === duel.challenger)
                    if (duel?.done) {
                      return (
                        <div className="duelwrap">
                          <div className="dueldone">
                            <div className="champlabel">擂台冠军 · 综合质量最高</div>
                            {winner ? (
                              <div className="champcard">
                                <img
                                  src={`http://127.0.0.1:${port}/thumb/${winner.id}`}
                                  alt={winner.filename}
                                  onDoubleClick={() => openPreview(winner.id)}
                                />
                                <div className="cname">
                                  <span>{winner.filename}</span>
                                  <span className="sc">综合 {Math.round(winner.total ?? 0)}</span>
                                </div>
                              </div>
                            ) : (
                              <p className="muted">没有可对比的照片。</p>
                            )}
                            <div className="duelacts">
                              {winner && (
                                <button className="btn pri" onClick={() => toggleStatus(winner.id, 'pick')}>
                                  标为精选
                                </button>
                              )}
                              <button className="btn" onClick={startDuel}>
                                重新 PK
                              </button>
                            </div>
                            <div className="elimrow">本轮淘汰 {duel?.eliminated.length ?? 0} 张</div>
                          </div>
                        </div>
                      )
                    }
                    if (!champ || !challenger) return null
                    return (
                      <div className="duelwrap">
                        <div className="duelprog">
                          两两对决，留优汰劣 · 还剩 {duel?.queue.length ?? 0} 位挑战者 · 已淘汰{' '}
                          {duel?.eliminated.length ?? 0}
                        </div>
                        <div className="duelvs">
                          {[champ, challenger].map((p, i) => (
                            <div className="duelside" key={p.id} onClick={() => pickDuelWinner(p.id)}>
                              <img
                                src={`http://127.0.0.1:${port}/thumb/${p.id}`}
                                alt={p.filename}
                                onDoubleClick={(e) => {
                                  e.stopPropagation()
                                  openPreview(p.id)
                                }}
                              />
                              <div className="cname">
                                <span>{p.filename}</span>
                                <span className="sc">{Math.round(p.total ?? 0)}</span>
                              </div>
                              <div className="pickhint">{i === 0 ? '选这张更好' : '这张更好'}</div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )
                  })()
                ) : (
                  <div
                    className="cmpgrid"
                    style={{ gridTemplateColumns: `repeat(${comparePhotos.length <= 2 ? comparePhotos.length : 2}, 1fr)` }}
                  >
                    {comparePhotos.map((p) => (
                      <div
                        className={`cmpcard ${p.status} ${selected === p.id ? 'sel' : ''}`}
                        key={p.id}
                        onClick={() => setSelected(p.id)}
                      >
                        <div
                          className={`cmpimg ${compareZoom ? 'zoom' : ''}`}
                          onDoubleClick={() => openPreview(p.id)}
                        >
                          <img src={`http://127.0.0.1:${port}/thumb/${p.id}`} alt={p.filename} />
                          {compareZoom && <span className="zoomtag">100% 对焦区</span>}
                        </div>
                        <div className="cmpinfo">
                          <div className="cmprow">
                            <span className="cname">{p.filename}</span>
                            {p.total != null && <span className="score">综合 {Math.round(p.total)}</span>}
                          </div>
                          <div className="minibars">
                            {[
                              ['清', p.sharpness],
                              ['曝', p.exposure]
                            ].map(([label, value]) => (
                              <div className="mb" key={label as string}>
                                <span className="l">{label}</span>
                                <i className="mbt">
                                  <i className="mbf" style={{ width: `${Math.max(0, Math.min(100, Number(value ?? 0)))}%` }} />
                                </i>
                                <b>{Math.round(Number(value ?? 0))}</b>
                              </div>
                            ))}
                          </div>
                          <div className="cmpbtns">
                            <button
                              className={`btn xs ${p.status === 'pick' ? 'pri' : ''}`}
                              onClick={(e) => {
                                e.stopPropagation()
                                toggleStatus(p.id, 'pick')
                              }}
                            >
                              {p.status === 'pick' ? '取消留用' : '留用'}
                            </button>
                            <button
                              className={`btn xs rej ${p.status === 'reject' ? 'onrej' : ''}`}
                              onClick={(e) => {
                                e.stopPropagation()
                                toggleStatus(p.id, 'reject')
                              }}
                            >
                              {p.status === 'reject' ? '取消淘汰' : '淘汰'}
                            </button>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </>
  )
}
