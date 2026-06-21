// 照片网格单元（library 切片）。从 App.tsx 的网格 .map 抽出，纯展示 + 回调 props。
import type { PhotoDto } from '@pixpilot/contracts'
import { STATUS_LABEL } from '../../shared/constants'

export function PhotoCard({
  photo: p,
  port,
  active,
  inCompare,
  onSelect,
  onPreview,
  onAddCompare
}: {
  photo: PhotoDto
  port: number
  active: boolean
  inCompare: boolean
  onSelect: () => void
  onPreview: () => void
  onAddCompare: () => void
}): React.JSX.Element {
  return (
    <figure className={`cell ${active ? 'sel' : ''}`} onClick={onSelect} onDoubleClick={onPreview}>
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
        <button
          className={`addcmp ${inCompare ? 'on' : ''}`}
          title={inCompare ? '已加入对比' : '加入对比'}
          onClick={(e) => {
            e.stopPropagation()
            onAddCompare()
          }}
        >
          ⇄
        </button>
      </div>
      <figcaption>
        <span className="fn" title={p.path}>
          {p.filename}
        </span>
      </figcaption>
    </figure>
  )
}
