// PreviewOverlay（review 切片）。从 AppShell 抽出，消费 AppStore。
import { STATUS_LABEL } from '../../shared/constants'
import { imageUrl } from '../../shared/format'
import { useAppStore } from '../../app/store'

export function PreviewOverlay(): React.JSX.Element {
  const {
    previewZoom,
    setPreviewZoom,
    previewPanMode,
    setPreviewPanMode,
    previewPan,
    setPreviewPan,
    previewDragRef,
    movePreview,
    closePreview,
    port,
    total,
    previewPhoto,
  } = useAppStore()

  if (!previewPhoto) return <></>

  return (
            <div className="photo-preview" onClick={closePreview}>
              <div
                className="preview-card"
                onClick={(e) => e.stopPropagation()}
                onWheel={(e) => {
                  e.preventDefault()
                  setPreviewZoom((z) => {
                    const next = Math.max(50, Math.min(500, z + (e.deltaY < 0 ? 20 : -20)))
                    if (next <= 100) setPreviewPan({ x: 0, y: 0 })
                    return next
                  })
                }}
              >
                <button className="preview-nav prev" onClick={(e) => {
                  e.stopPropagation()
                  movePreview(-1)
                }} title="上一张">
                  ‹
                </button>
                <button className="preview-nav next" onClick={(e) => {
                  e.stopPropagation()
                  movePreview(1)
                }} title="下一张">
                  ›
                </button>
                <button
                  className={`preview-move ${previewPanMode ? 'on' : ''}`}
                  onClick={() => setPreviewPanMode((v) => !v)}
                  title={previewPanMode ? '关闭移动图片' : '移动图片'}
                >
                  ✥
                </button>
                <button className="preview-close" onClick={closePreview} title="关闭">
                  ×
                </button>
                <div
                  className={`preview-stage ${previewPanMode && previewZoom > 100 ? 'pan' : ''}`}
                  onMouseDown={(e) => {
                    if (!previewPanMode || previewZoom <= 100) return
                    e.preventDefault()
                    previewDragRef.current = {
                      startX: e.clientX,
                      startY: e.clientY,
                      originX: previewPan.x,
                      originY: previewPan.y
                    }
                  }}
                  onMouseMove={(e) => {
                    const drag = previewDragRef.current
                    if (!drag) return
                    setPreviewPan({
                      x: drag.originX + e.clientX - drag.startX,
                      y: drag.originY + e.clientY - drag.startY
                    })
                  }}
                  onMouseUp={() => {
                    previewDragRef.current = null
                  }}
                  onMouseLeave={() => {
                    previewDragRef.current = null
                  }}
                >
                  <img
                    src={imageUrl(port, 'original', previewPhoto.id)}
                    alt={previewPhoto.filename}
                    draggable={false}
                    style={{
                      transform: `translate(${previewPan.x}px, ${previewPan.y}px) scale(${previewZoom / 100})`
                    }}
                  />
                </div>
                <div className="preview-meta">
                  <span className="preview-name">{previewPhoto.filename}</span>
                  <div className="preview-zoom">
                    <span>{previewZoom}%</span>
                    <input
                      type="range"
                      min={50}
                      max={500}
                      step={10}
                      value={previewZoom}
                      onChange={(e) => {
                        const next = Number(e.target.value)
                        setPreviewZoom(next)
                        if (next <= 100) setPreviewPan({ x: 0, y: 0 })
                      }}
                    />
                  </div>
                  {previewPhoto.total != null && (
                    <span className="score">综合 {Math.round(previewPhoto.total)}</span>
                  )}
                  {previewPhoto.status !== 'none' && (
                    <span className={`preview-status ${previewPhoto.status}`}>
                      {STATUS_LABEL[previewPhoto.status]}
                    </span>
                  )}
                </div>
              </div>
            </div>
  )
}
