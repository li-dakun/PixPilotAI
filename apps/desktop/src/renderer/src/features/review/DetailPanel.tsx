// 右侧详情面板（review 切片）：评分明细 / EXIF / AI 解读 / 状态操作。消费 AppStore。
import { STATUS_LABEL } from "../../shared/constants";
import { fmtShot, imageUrl } from "../../shared/format";
import { aiSummary } from "../../shared/photo";
import { ScoreLayer } from "../../shared/components/ScoreLayer";
import { useAppStore } from "../../app/store";

export function DetailPanel(): React.JSX.Element {
  const {
    info,
    error,
    filter,
    detail,
    rescoring,
    modelsStatus,
    packBusy,
    toggleStatus,
    applyFavorite,
    runRescore,
    selectPack,
    pick,
    openPreview,
    ready,
    port,
    total,
    repOf,
    detailCollapsed,
    setDetailCollapsed,
  } = useAppStore();

  return (
    <aside className={`detail ${detailCollapsed ? "collapsed" : ""}`}>
      <div className="detail-head">
        <button
          className="detail-toggle"
          onClick={() => setDetailCollapsed((v) => !v)}
          title={detailCollapsed ? "展开右侧详情" : "隐藏右侧详情"}
        >
          {detailCollapsed ? "‹" : "›"}
        </button>
      </div>
      <div className="detail-body">
        {!detail ? (
          <div className="detail-empty">
            <p className="muted">选择一张照片查看详情、评分与 EXIF。</p>
          </div>
        ) : (
          <>
          <div className="dthumb">
            <img
              src={imageUrl(port, "original", detail.id)}
              alt={detail.filename}
              onDoubleClick={() => openPreview(detail.id)}
              title="双击放大查看（支持缩放/平移）"
              style={{ cursor: "zoom-in" }}
            />
            {detail.status !== "none" && (
              <span className={`dstatus ${detail.status}`}>
                {STATUS_LABEL[detail.status]}
              </span>
            )}
            <button
              className={`favbtn ${detail.favorite ? "on" : ""}`}
              onClick={() => void applyFavorite(detail.id, !detail.favorite)}
              title={detail.favorite ? "取消收藏" : "收藏"}
            >
              {detail.favorite ? "♥" : "♡"}
            </button>
          </div>
          <div className="fname" title={detail.filename}>
            {detail.filename}
          </div>
          <div className="meta" title={detail.path}>
            {detail.exif.camera || detail.camera || "未知机身"}
            {detail.exif.lens ? ` · ${detail.exif.lens}` : ""}
            <br />
            {[
              detail.exif.fnumber != null ? `f/${detail.exif.fnumber}` : null,
              detail.exif.shutter ? `${detail.exif.shutter}s` : null,
              detail.exif.iso != null ? `ISO ${detail.exif.iso}` : null,
              detail.exif.focal != null ? `${detail.exif.focal}mm` : null,
            ]
              .filter(Boolean)
              .join(" · ") || "无 EXIF 拍摄参数"}
            <br />
            {fmtShot(detail.shot_at)}
            {detail.width && detail.height
              ? ` · ${detail.width}×${detail.height}`
              : ""}
          </div>

          <div className="dsec">评分明细 · V2.0</div>
          {detail.scores ? (
            <div className="v2score">
              <div className="score-top">
                <span className="grade-badge">{detail.scores.grade}</span>
                <span className="score-total">
                  综合 {Math.round(detail.scores.total)}
                </span>
                <span className="score-mode">{detail.scores.mode}</span>
              </div>
              <div className="score-engine">
                评分引擎：{detail.scores.engine}
              </div>
              <ScoreLayer
                title="技术质量"
                score={detail.scores.technical.score}
                dims={[
                  ["清晰度", detail.scores.technical.sharpness],
                  ["曝光", detail.scores.technical.exposure],
                  ["色彩", detail.scores.technical.color],
                  ["白平衡", detail.scores.technical.white_balance],
                  ["噪点", detail.scores.technical.noise],
                  ["动态范围", detail.scores.technical.dynamic_range],
                ]}
              />
              <ScoreLayer
                title="构图质量"
                score={detail.scores.composition.score}
                dims={[
                  ["主体突出", detail.scores.composition.subject],
                  ["视觉平衡", detail.scores.composition.balance],
                  ["引导关系", detail.scores.composition.guide],
                  ["空间利用", detail.scores.composition.space],
                  ["层次感", detail.scores.composition.layers],
                ]}
              />
              <ScoreLayer
                title="审美质量"
                score={detail.scores.aesthetic.score}
                dims={[
                  ["色彩美学", detail.scores.aesthetic.color_aesthetic],
                  ["光影美学", detail.scores.aesthetic.light],
                  ["情绪氛围", detail.scores.aesthetic.mood],
                  ["风格统一", detail.scores.aesthetic.style],
                  ["创意表达", detail.scores.aesthetic.creativity],
                ]}
              />
              {modelsStatus?.deep_enabled &&
                detail.scores.specialized.label && (
                  <div className="slayer">
                    <div className="slayer-head">
                      <span className="slayer-name">
                        {detail.scores.specialized.label}
                      </span>
                      {detail.scores.specialized.score != null ? (
                        <b>{Math.round(detail.scores.specialized.score)}</b>
                      ) : (
                        <em className="sdim-pend">
                          {modelsStatus?.deep_enabled ? "推理中" : "待接入"}
                        </em>
                      )}
                    </div>
                    <div
                      className="slayer-note"
                      title={
                        modelsStatus?.deep_enabled
                          ? detail.scores.specialized.conclusion ||
                            `专项层深度模型已开启：${detail.scores.specialized.source || "人脸 / 场景 / 动作 / 商品"}`
                          : "专项层需深度模型（人脸 / 场景 / 动作 / 商品）"
                      }
                    >
                      {modelsStatus?.deep_enabled
                        ? detail.scores.specialized.conclusion ||
                          `专项层深度模型已开启：${detail.scores.specialized.source || "人脸 / 场景 / 动作 / 商品"}`
                        : "专项层需深度模型（人脸 / 场景 / 动作 / 商品）"}
                    </div>
                  </div>
                )}
              {modelsStatus?.deep_enabled &&
                detail.scores.face &&
                detail.scores.face.face_count > 0 && (
                  <div
                    className={`face-info ${detail.scores.face.any_closed ? "warn" : ""}`}
                  >
                    <b>人脸分析</b>
                    <span>
                      {detail.scores.face.face_count} 张人脸 · 主脸{" "}
                      {Math.round(
                        (detail.scores.face.main_face_ratio || 0) * 100,
                      )}
                      %
                      {detail.scores.face.any_closed
                        ? " · ⚠ 闭眼/眯眼"
                        : " · 睁眼正常"}
                      {detail.scores.face.faces?.[0]?.sex
                        ? ` · ${detail.scores.face.faces[0].sex === "M" ? "男" : "女"}${
                            detail.scores.face.faces[0].age ?? ""
                          }`
                        : ""}
                    </span>
                  </div>
                )}
              {modelsStatus?.deep_enabled &&
                (detail.scores.emotion ||
                  detail.scores.narrative ||
                  detail.scores.moment) && (
                  <div className="soft-dims">
                    <div className="soft-dims-head">
                      深度维度 · 情绪 / 叙事 / 瞬间（CLIP 零样本）
                    </div>
                    {(
                      [
                        ["情绪识别", detail.scores.emotion],
                        ["叙事评分", detail.scores.narrative],
                        ["决定性瞬间", detail.scores.moment],
                      ] as const
                    ).map(([label, d]) =>
                      d ? (
                        <div
                          className="soft-dim-row"
                          key={label}
                          title={d.source || ""}
                        >
                          <span className="sd-label">{label}</span>
                          <div className="sd-bar">
                            <i
                              style={{
                                width: `${Math.max(0, Math.min(100, Math.round(d.score)))}%`,
                              }}
                            />
                          </div>
                          <b>{Math.round(d.score)}</b>
                        </div>
                      ) : null,
                    )}
                  </div>
                )}
              {modelsStatus?.deep_enabled &&
                detail.scores.deep_models &&
                detail.scores.deep_models.length > 0 && (
                  <div className="deep-score-list">
                    {detail.scores.deep_models.map((m) => (
                      <div
                        className={`deep-score-row ${m.status}`}
                        key={m.name}
                        title={m.message}
                      >
                        <span>{m.doc_model}</span>
                        <em>{m.weight_percent}%</em>
                        <b>
                          {m.status === "score" && m.score != null
                            ? Math.round(m.score)
                            : m.status === "inferencing"
                              ? "推理中"
                              : m.status === "error"
                                ? "失败"
                                : "待接入"}
                        </b>
                      </div>
                    ))}
                  </div>
                )}
              {detail.scores.tags.length > 0 && (
                <div className="score-tags">
                  {detail.scores.tags.map((t) => (
                    <span className="stag" key={t}>
                      {t}
                    </span>
                  ))}
                </div>
              )}
              {detail.scores.problems?.length > 0 && (
                <div className="problem-list">
                  <div className="problem-head">
                    <span>问题检测</span>
                    <b>扣 {Math.round(detail.scores.problem_penalty ?? 0)}</b>
                  </div>
                  {detail.scores.problems.slice(0, 6).map((p) => (
                    <div className="problem-row" key={`${p.type}-${p.label}`}>
                      <span className={`psev sev-${p.severity}`}>
                        {p.severity}
                      </span>
                      <span className="plabel">{p.label}</span>
                      <span className="pscore">{Math.round(p.score)}</span>
                      <em>{p.hint}</em>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ) : (
            <div className="aireason">
              这张导入早于 V2.0 评分引擎，暂无详细评分。
              <button
                className="btn xs"
                style={{ marginTop: 8, width: "100%" }}
                onClick={() => void runRescore()}
                disabled={rescoring}
              >
                {rescoring ? "评分中…" : "对本相薄运行 V2.0 评分"}
              </button>
            </div>
          )}

          <div className="dsec">AI 分析</div>
          <div className="aireason">{aiSummary(detail, repOf(detail.id))}</div>

          <div className="dsec">所属分组</div>
          <div
            className="aireason"
            title={`${detail.category || "未识别主题"} · 相薄「${detail.album_name || "—"}」`}
          >
            {detail.group
              ? `相似组 #${String(detail.group.group_id).padStart(3, "0")}（${detail.group.size} 张）· 组内第 ${detail.group.rank + 1}${repOf(detail.id) ? " · 代表" : ""}`
              : "独立照片（未入相似组）"}
          </div>

          {modelsStatus?.deep_enabled && (
            <>
              <div className="dsec">
                深度模型接入 · {modelsStatus.deep_enabled ? "已开启" : "未开启"}{" "}
                · {modelsStatus.ready}/{modelsStatus.total}
              </div>
              <div
                className={`deep-runtime ${modelsStatus.deep_enabled ? "on" : ""}`}
              >
                <div>
                  <b>{modelsStatus.engine}</b>
                  <span>
                    {modelsStatus.gpu.supported
                      ? `GPU：${modelsStatus.gpu.providers.join(" / ")}`
                      : modelsStatus.gpu.message}
                  </span>
                </div>
                <em>
                  {modelsStatus.deep_enabled
                    ? "已应用到智能分类与深度评分（CLIP 场景/美学 + 人脸/闭眼）"
                    : "点击右下角开启深度模型"}
                </em>
              </div>
              {modelsStatus.packs && modelsStatus.packs.length > 0 && (
                <div className="packs">
                  <div className="packs-title">
                    模型包（可插拔 · 点击选用，按所选包重新推理）
                  </div>
                  {modelsStatus.packs.map((p) => {
                    const active = modelsStatus.active_pack === p.key;
                    // Pro 增强版需 GPU：不支持 GPU 的电脑禁止下载/切换。
                    const gpuBlocked =
                      p.tier === "pro" && !modelsStatus.gpu.supported;
                    const label = active
                      ? "✓ 使用中"
                      : packBusy === p.key
                        ? "处理中…"
                        : gpuBlocked
                          ? "需 GPU"
                          : p.downloadable
                            ? "下载并启用"
                            : "选用";
                    return (
                      <div
                        className={`pack-row ${p.status} ${active ? "active" : ""} ${gpuBlocked ? "disabled" : ""}`}
                        key={p.key}
                        role="button"
                        title={
                          gpuBlocked
                            ? modelsStatus.gpu.message ||
                              "当前电脑不支持 GPU，无法下载/启用 Pro 增强版"
                            : undefined
                        }
                        onClick={() =>
                          gpuBlocked ? undefined : void selectPack(p.key)
                        }
                      >
                        <div className="pack-head">
                          <span className={`pack-badge ${p.tier}`}>
                            {p.tier === "basic" ? "基础" : "Pro"}
                          </span>
                          <b>{p.name}</b>
                          <em>
                            {p.status === "ready"
                              ? "已就绪"
                              : p.status === "partial"
                                ? `${p.present}/${p.total}`
                                : `${(p.download_size / 1e6).toFixed(0)}MB`}
                          </em>
                          <span className={`pack-use ${active ? "on" : ""}`}>
                            {label}
                          </span>
                        </div>
                        <div className="pack-caps">
                          {p.capabilities.join(" · ")}
                        </div>
                      </div>
                    );
                  })}
                  {modelsStatus.capabilities && (
                    <div className="cap-grid">
                      {modelsStatus.capabilities.map((cap) => (
                        <div
                          className={`cap ${cap.state}`}
                          key={cap.key}
                          title={
                            cap.note ? `${cap.model} · ${cap.note}` : cap.model
                          }
                        >
                          <span className="cap-label">{cap.label}</span>
                          <span className="cap-state">
                            {cap.state === "ready"
                              ? "已启用"
                              : cap.state === "download"
                                ? "下载 Pro"
                                : cap.state === "planned"
                                  ? "规划中"
                                  : "未启用"}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </>
          )}

          <div className="dsec">分类与相薄</div>
          <div className="aireason">
            {detail.category || "未识别主题"} · 相薄「{detail.album_name || "—"}
            」{detail.favorite ? " · ♥ 已收藏" : ""}
          </div>

          <div className="dacts">
            <button
              className={`btn xs ${detail.status === "pick" ? "pri" : ""}`}
              onClick={() => toggleStatus(detail.id, "pick")}
              title={detail.status === "pick" ? "取消精选" : "标为精选"}
            >
              {detail.status === "pick" ? "取消精选" : "P 精选"}
            </button>
            <button
              className={`btn xs ${detail.status === "maybe" ? "on" : ""}`}
              onClick={() => toggleStatus(detail.id, "maybe")}
              title={detail.status === "maybe" ? "取消待定" : "标为待定"}
            >
              {detail.status === "maybe" ? "取消待定" : "U 待定"}
            </button>
            <button
              className={`btn xs rej ${detail.status === "reject" ? "onrej" : ""}`}
              onClick={() => toggleStatus(detail.id, "reject")}
              title={detail.status === "reject" ? "取消废片" : "标为废片"}
            >
              {detail.status === "reject" ? "取消废片" : "X 废片"}
            </button>
          </div>
        </>
        )}
      </div>
    </aside>
  );
}
