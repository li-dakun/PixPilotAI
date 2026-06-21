// ProjectView（project 切片）。从 AppShell 抽出，消费 AppStore。
import { STATUS_LABEL } from '../../shared/constants'
import { useAppStore } from '../../app/store'

export function ProjectView(): React.JSX.Element {
  const {
    root,
    setView,
    setAlbumNavOpen,
    setSelectionNavOpen,
    setFilter,
    counts,
    selected,
    setSelected,
    pick,
    projectPhotos,
    openPreview,
    port,
    scanning,
    total,
    analyzedTotal,
    favoriteTotal,
  } = useAppStore()

  return (
              <div className="project-overview">
                <div className="overview-cards">
                  <div className="overview-card">
                    <i className="overview-mark total" />
                    <span>总照片</span>
                    <b>{total.toLocaleString()}</b>
                  </div>
                  <div className="overview-card">
                    <i className="overview-mark analyzed" />
                    <span>已分析</span>
                    <b>{analyzedTotal.toLocaleString()}</b>
                  </div>
                  <button
                    className="overview-card clickable"
                    onClick={() => {
                      setSelectionNavOpen(true)
                      setAlbumNavOpen(false)
                      setView('all')
                      setFilter('pick')
                    }}
                  >
                    <i className="overview-mark pick" />
                    <span>精选推荐</span>
                    <b>{(counts.pick ?? 0).toLocaleString()}</b>
                  </button>
                  <button
                    className="overview-card clickable"
                    onClick={() => {
                      setSelectionNavOpen(true)
                      setAlbumNavOpen(false)
                      setView('all')
                      setFilter('fav')
                    }}
                  >
                    <i className="overview-mark favorite" />
                    <span>已收藏</span>
                    <b>{favoriteTotal.toLocaleString()}</b>
                  </button>
                </div>
                {!root ? (
                  <div className="center pad">
                    <p className="muted">点击左侧加号导入相薄文件。</p>
                  </div>
                ) : projectPhotos.length === 0 ? (
                  <div className="center pad">
                    <p className="muted">{scanning ? '正在索引文件…' : '当前相薄暂无图片。'}</p>
                  </div>
                ) : (
                  <div className="grid overview-grid">
                    {projectPhotos.map((p) => (
                      <figure
                        className={`cell ${selected === p.id ? 'sel' : ''}`}
                        key={p.id}
                        onClick={() => setSelected(p.id)}
                        onDoubleClick={() => openPreview(p.id)}
                      >
                        <div className="cellimg">
                          {p.thumb_ok ? (
                            <img
                              src={`http://127.0.0.1:${port}/thumb/${p.id}`}
                              loading="lazy"
                              decoding="async"
                              alt={p.filename}
                            />
                          ) : (
                            <div className="nothumb">{p.ext.toUpperCase()}</div>
                          )}
                          {p.status !== 'none' && (
                            <span className={`sdot ${p.status}`} title={STATUS_LABEL[p.status]} />
                          )}
                          {p.total != null && <span className="sbadge">{Math.round(p.total)}</span>}
                        </div>
                        <figcaption>
                          <span className="fn" title={p.path}>
                            {p.filename}
                          </span>
                        </figcaption>
                      </figure>
                    ))}
                  </div>
                )}
              </div>
  )
}
