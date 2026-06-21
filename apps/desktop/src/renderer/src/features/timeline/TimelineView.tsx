// TimelineView（timeline 切片）。从 AppShell 抽出，消费 AppStore。
import { fmtTimeRange } from '../../shared/format'
import { useAppStore } from '../../app/store'

export function TimelineView(): React.JSX.Element {
  const {
    timeline,
    timelineGap,
    setTimelineGap,
    selected,
    setSelected,
    loadTimeline,
    openPreview,
    port,
    total,
  } = useAppStore()

  return (
              <>
                <div className="tlbar">
                  <span className="tlabel">分段间隔</span>
                  <select
                    className="tselect"
                    value={timelineGap}
                    onChange={(e) => {
                      const g = Number(e.target.value)
                      setTimelineGap(g)
                      void loadTimeline(g)
                    }}
                  >
                    <option value={1}>1 分钟</option>
                    <option value={3}>3 分钟</option>
                    <option value={5}>5 分钟</option>
                    <option value={15}>15 分钟</option>
                    <option value={30}>30 分钟</option>
                  </select>
                  <span className="muted">{timeline.length} 段</span>
                </div>
                {timeline.length === 0 ? (
                  <div className="center pad">
                    <p className="muted">暂无时间线数据，按拍摄时间自动分段。</p>
                  </div>
                ) : (
                  <div className="glist">
                  {timeline.map((seg) => (
                    <section className="gcard" key={seg.index}>
                      <div
                        className={`grep ${selected === seg.rep_photo_id ? 'sel' : ''}`}
                        onClick={() => setSelected(seg.rep_photo_id)}
                        onDoubleClick={() => openPreview(seg.rep_photo_id)}
                      >
                        <img
                          src={`http://127.0.0.1:${port}/thumb/${seg.rep_photo_id}`}
                          loading="lazy"
                          alt="时段代表"
                        />
                        <span className="gbadge">{seg.count} 张</span>
                      </div>
                      <div className="gbody">
                        <div className="grow1">
                          <span className="gtitle">时段 {seg.index}</span>
                          <span className="gsub">{fmtTimeRange(seg.start, seg.end)}</span>
                        </div>
                        <div className="reason">
                          按拍摄时间自动分段（间隔超 30 分钟切段）· 代表为段内综合分最高
                        </div>
                        <div className="gstrip">
                          {seg.members.map((m) => (
                            <figure
                              className={`gmini ${m.id === seg.rep_photo_id ? 'best' : ''} ${selected === m.id ? 'sel' : ''}`}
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
                    </section>
                  ))}
                  </div>
                )}
              </>
  )
}
