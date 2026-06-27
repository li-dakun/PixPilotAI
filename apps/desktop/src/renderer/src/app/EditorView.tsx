import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import "../styles/editor.css";
import type { EditorRenderResult, PhotoDto } from "@pixpilot/contracts";

/* ============================================================
 * 核心精修编辑器（自研实现，接本地 OpenCV 引擎）
 * 参数键与 sidecar/editor.py 对齐。
 * ========================================================== */

type ParamVal = number | string;
type Params = Record<string, ParamVal>;

interface Ctrl {
  key: string;
  label: string;
  min: number;
  max: number;
  def: number;
  track?: "temp" | "tint";
  dual?: { l: string; r: string };
}
type Group =
  | {
      kind: "sliders";
      id: string;
      title: string;
      controls: Ctrl[];
      note?: string;
      beta?: boolean;
    }
  | { kind: "filter"; id: string; title: string }
  | { kind: "hsl"; id: string; title: string }
  | { kind: "makeup"; id: string; title: string; note?: string };

interface MakeupItem {
  key: string;
  label: string;
  colorKey?: string;
  colors?: string[];
}
const MAKEUP_ITEMS: MakeupItem[] = [
  {
    key: "lipstick",
    label: "口红",
    colorKey: "lipstick_color",
    colors: ["#c81e2c", "#8e2f2f", "#d2622f", "#e89aa0", "#7a2840", "#c95b86"],
  },
  {
    key: "blush",
    label: "腮红",
    colorKey: "blush_color",
    colors: ["#e87a7a", "#e89aa0", "#d4607a", "#e0956f"],
  },
  {
    key: "eyeshadow",
    label: "眼影",
    colorKey: "eyeshadow_color",
    colors: ["#7a4b6b", "#8a5a3a", "#9c6b8a", "#5a4a6a"],
  },
  {
    key: "pupil",
    label: "美瞳",
    colorKey: "pupil_color",
    colors: [
      "#5a3b2a",
      "#7a7a7a",
      "#3a7bd5",
      "#5dca6a",
      "#7a5a9a",
      "#9a6a3a",
      "#222222",
    ],
  },
  { key: "brow", label: "眉毛加深" },
];

const bp = (key: string, label: string, track?: "temp" | "tint"): Ctrl => ({
  key,
  label,
  min: -100,
  max: 100,
  def: 0,
  track,
});
const up = (key: string, label: string, def = 0): Ctrl => ({
  key,
  label,
  min: 0,
  max: 100,
  def,
});
const dualCtrl = (key: string, label: string): Ctrl => ({
  key,
  label,
  min: 0,
  max: 100,
  def: 0,
  dual: { l: `${key}_l`, r: `${key}_r` },
});

const PORTRAIT_GROUPS: Group[] = [
  {
    kind: "sliders",
    id: "blemish",
    title: "祛除瑕疵",
    controls: [
      up("blemish", "祛斑祛痘"),
      up("dark_circle", "祛黑眼圈"),
      up("nasolabial", "祛法令纹"),
    ],
  },
  {
    kind: "sliders",
    id: "skin",
    title: "皮肤调整",
    controls: [
      up("skin_neutral", "中性灰磨皮"),
      up("skin_lf", "高低频磨皮·低频"),
      bp("skin_hf", "高低频磨皮·高频"),
      up("skin_surface", "表面磨皮"),
      up("skin_moist", "水润磨皮"),
    ],
  },
  {
    kind: "sliders",
    id: "skincolor",
    title: "肤色",
    controls: [
      up("whiten", "肤色美白"),
      up("translucent", "肤色透亮"),
      up("ruddy", "皮肤红润"),
      bp("skin_temp", "肤色色温", "temp"),
      bp("skin_tint", "肤色色调", "tint"),
    ],
  },
  {
    kind: "sliders",
    id: "reshape",
    title: "五官重塑",
    note: "基于人脸 106 关键点自动定位；未检测到人脸时回退近似处理。",
    controls: [
      dualCtrl("eye_size", "大眼"),
      dualCtrl("face_slim", "瘦脸"),
      up("slim_temple", "瘦太阳穴"),
      up("nose_width", "瘦鼻"),
      bp("mouth_size", "嘴型大小"),
      bp("chin", "下巴长短"),
      up("eye_bright", "亮眼"),
    ],
  },
  {
    kind: "makeup",
    id: "makeup",
    title: "妆容",
    note: "需要检测到人脸；按器官关键点区域上妆。",
  },
  {
    kind: "sliders",
    id: "clarity",
    title: "清晰度",
    controls: [
      up("clarity", "清晰度"),
      up("sharpen", "锐化"),
      up("detail", "细节增强"),
    ],
  },
];

const HSL_COLORS: Array<{ key: string; label: string }> = [
  { key: "red", label: "红" },
  { key: "orange", label: "橙" },
  { key: "yellow", label: "黄" },
  { key: "green", label: "绿" },
  { key: "lightgreen", label: "浅绿" },
  { key: "blue", label: "蓝" },
  { key: "purple", label: "紫" },
  { key: "magenta", label: "洋红" },
];

const COLOR_GROUPS: Group[] = [
  { kind: "filter", id: "filter", title: "滤镜" },
  {
    kind: "sliders",
    id: "basic",
    title: "基础调色",
    controls: [
      bp("temp", "色温", "temp"),
      bp("tint", "色调", "tint"),
      bp("exposure", "曝光"),
      bp("brightness", "亮度"),
      bp("contrast", "对比度"),
      bp("highlights", "高光"),
      bp("shadows", "阴影"),
      bp("whites", "白色"),
      bp("blacks", "黑色"),
      bp("vibrance", "自然饱和度"),
      bp("saturation", "饱和度"),
    ],
  },
  {
    kind: "sliders",
    id: "curve",
    title: "曲线",
    controls: [
      bp("curve_hi", "高光"),
      bp("curve_light", "亮调"),
      bp("curve_dark", "暗调"),
      bp("curve_shadow", "阴影"),
    ],
  },
  { kind: "hsl", id: "hsl", title: "HSL" },
];

const LUT_OPTIONS: Array<{ value: string; label: string; css: string }> = [
  {
    value: "none",
    label: "原图",
    css: "linear-gradient(135deg,#3a3f49,#2c313b)",
  },
  {
    value: "bright",
    label: "明亮通透",
    css: "linear-gradient(135deg,#e6d6b0,#cdb98e)",
  },
  {
    value: "cream",
    label: "奶油",
    css: "linear-gradient(135deg,#e9d3c0,#caa98f)",
  },
  {
    value: "teal",
    label: "青橙",
    css: "linear-gradient(135deg,#9fb3a6,#5e7d86)",
  },
  {
    value: "retro",
    label: "复古",
    css: "linear-gradient(135deg,#b39b7e,#7e6a55)",
  },
  {
    value: "gray",
    label: "灰调",
    css: "linear-gradient(135deg,#b5b3a8,#7d7d76)",
  },
];

const ALL_SLIDER_CTRLS: Ctrl[] = [
  ...PORTRAIT_GROUPS.flatMap((g) => (g.kind === "sliders" ? g.controls : [])),
  ...COLOR_GROUPS.flatMap((g) => (g.kind === "sliders" ? g.controls : [])),
];

const DEFAULTS: Params = (() => {
  const d: Params = { lut: "none", lut_intensity: 100 };
  for (const c of ALL_SLIDER_CTRLS) {
    d[c.key] = c.def;
    if (c.dual) {
      d[c.dual.l] = c.def;
      d[c.dual.r] = c.def;
    }
  }
  for (const c of HSL_COLORS) {
    d[`hsl_${c.key}_h`] = 0;
    d[`hsl_${c.key}_s`] = 0;
    d[`hsl_${c.key}_l`] = 0;
  }
  for (const m of MAKEUP_ITEMS) {
    d[m.key] = 0;
    if (m.colorKey && m.colors) d[m.colorKey] = m.colors[0];
  }
  return d;
})();

function hasEdits(p: Params): boolean {
  for (const k of Object.keys(DEFAULTS)) {
    if (k.endsWith("_color")) continue;
    if (p[k] !== undefined && p[k] !== DEFAULTS[k]) return true;
  }
  return false;
}

function imgUrl(port: number, kind: "thumb" | "original", id: number): string {
  return `http://127.0.0.1:${port}/${kind}/${id}`;
}

interface Props {
  photos: PhotoDto[];
  initialId: number | null;
  port: number;
  search: string;
  onSearchChange: (value: string) => void;
  onImport: () => void;
  importDisabled: boolean;
  onClose: () => void;
}

export default function EditorView({
  photos,
  initialId,
  port,
  search,
  onSearchChange,
  onImport,
  importDisabled,
  onClose,
}: Props): React.JSX.Element {
  const editable = useMemo(
    () => photos.filter((p) => p.status !== "reject"),
    [photos],
  );
  const [activeId, setActiveId] = useState<number | null>(
    initialId ?? editable[0]?.id ?? photos[0]?.id ?? null,
  );
  const [mode, setMode] = useState<"portrait" | "color">("portrait");
  const [paramsMap, setParamsMap] = useState<Record<number, Params>>({});
  const [resultMap, setResultMap] = useState<Record<string, string>>({});
  const [openGroups, setOpenGroups] = useState<Set<string>>(
    new Set(["blemish", "skin", "basic", "filter"]),
  );
  const [hslTab, setHslTab] = useState<"h" | "s" | "l">("h");
  const [linked, setLinked] = useState<Record<string, boolean>>({
    eye_size: true,
    face_slim: true,
  });
  const [busy, setBusy] = useState(false);
  const [compare, setCompare] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [toast, setToast] = useState<string | null>(null);

  const renderSeq = useRef(0);
  const debounceRef = useRef<number | null>(null);
  const sourceList = editable.length ? editable : photos;
  const list = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) return sourceList;
    return sourceList.filter((photo) =>
      photo.filename.toLowerCase().includes(query),
    );
  }, [search, sourceList]);

  const params =
    activeId != null ? (paramsMap[activeId] ?? DEFAULTS) : DEFAULTS;
  const edited = hasEdits(params);

  const showToast = useCallback((m: string) => {
    setToast(m);
    window.setTimeout(() => setToast((c) => (c === m ? null : c)), 1600);
  }, []);

  const setParam = useCallback(
    (key: string, value: ParamVal) => {
      if (activeId == null) return;
      setParamsMap((prev) => {
        const cur = prev[activeId] ?? DEFAULTS;
        return { ...prev, [activeId]: { ...cur, [key]: value } };
      });
    },
    [activeId],
  );

  const resetCurrent = useCallback(() => {
    if (activeId == null) return;
    setParamsMap((prev) => ({ ...prev, [activeId]: { ...DEFAULTS } }));
    showToast("已复位到原图");
  }, [activeId, showToast]);

  // 参数变化 → 防抖渲染（仅在有编辑时调用引擎）
  const cacheKey =
    activeId != null ? `${activeId}:${JSON.stringify(params)}` : "";
  useEffect(() => {
    if (activeId == null) return;
    if (!edited) {
      setBusy(false);
      return;
    }
    if (resultMap[cacheKey]) return;
    if (debounceRef.current) window.clearTimeout(debounceRef.current);
    setBusy(true);
    const seq = ++renderSeq.current;
    debounceRef.current = window.setTimeout(async () => {
      try {
        const res: EditorRenderResult = await window.api.editorRender({
          photo_id: activeId,
          params,
        });
        if (seq !== renderSeq.current) return;
        setResultMap((prev) => ({
          ...prev,
          [cacheKey]: `http://127.0.0.1:${port}${res.url}`,
        }));
      } catch (e) {
        if (seq === renderSeq.current)
          showToast(e instanceof Error ? e.message : "渲染失败");
      } finally {
        if (seq === renderSeq.current) setBusy(false);
      }
    }, 320);
    return () => {
      if (debounceRef.current) window.clearTimeout(debounceRef.current);
    };
  }, [activeId, cacheKey, edited, params, port, resultMap, showToast]);

  useEffect(() => {
    setZoom(1);
    setCompare(false);
  }, [activeId]);

  useEffect(() => {
    if (list.length === 0) {
      if (activeId != null) setActiveId(null);
    } else if (!list.some((photo) => photo.id === activeId)) {
      setActiveId(list[0].id);
    }
  }, [activeId, list]);

  const exportCurrent = useCallback(async () => {
    if (activeId == null) return;
    setBusy(true);
    try {
      const res = await window.api.editorRender({
        photo_id: activeId,
        params,
        export: true,
      });
      showToast(
        res.export_path
          ? "已导出到照片目录的「AI修图」文件夹"
          : "已生成精修结果",
      );
    } catch (e) {
      showToast(e instanceof Error ? e.message : "导出失败");
    } finally {
      setBusy(false);
    }
  }, [activeId, params, showToast]);

  const toggleGroup = useCallback((id: string) => {
    setOpenGroups((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  }, []);

  const originalUrl =
    activeId != null ? imgUrl(port, "original", activeId) : "";
  const displayUrl =
    compare || !edited ? originalUrl : (resultMap[cacheKey] ?? originalUrl);
  const groups = mode === "portrait" ? PORTRAIT_GROUPS : COLOR_GROUPS;
  const activePhoto =
    activeId != null ? list.find((p) => p.id === activeId) : null;
  const activeIndex = list.findIndex((p) => p.id === activeId);

  const renderDual = (c: Ctrl): React.JSX.Element => {
    const d = c.dual as { l: string; r: string };
    const isLinked = linked[c.key] ?? true;
    const vl = Number(params[d.l] ?? c.def);
    const vr = Number(params[d.r] ?? c.def);
    const onSide = (key: string, val: number): void => {
      if (isLinked) {
        setParam(d.l, val);
        setParam(d.r, val);
      } else {
        setParam(key, val);
      }
    };
    const rows: Array<[string, string, number]> = [
      ["左", d.l, vl],
      ["右", d.r, vr],
    ];
    return (
      <div className="ed-dual" key={c.key}>
        <div className="ed-dual-h">
          <span>
            {c.label}
            <span className="ed-dual-tag">
              {isLinked ? "左右联动" : "左右独立"}
            </span>
          </span>
          <button
            className={`ed-linkbtn ${isLinked ? "on" : ""}`}
            title={isLinked ? "点击解除左右联动" : "点击恢复左右联动"}
            onClick={() => setLinked((p) => ({ ...p, [c.key]: !isLinked }))}
          >
            {isLinked ? "🔗" : "⛓️‍💥"}
          </button>
        </div>
        {rows.map(([lbl, key, val]) => (
          <div className="ed-sld" key={key} style={{ margin: "5px 0" }}>
            <div className="ed-sh">
              <span style={{ color: "var(--muted)" }}>{lbl}</span>
              <span
                className="ed-v"
                onClick={() => onSide(key, 0)}
                title="点击归零"
              >
                {Math.round(val)}
              </span>
            </div>
            <input
              type="range"
              min={c.min}
              max={c.max}
              step={1}
              value={val}
              onChange={(e) => onSide(key, Number(e.target.value))}
            />
          </div>
        ))}
      </div>
    );
  };

  const renderSlider = (c: Ctrl): React.JSX.Element => {
    if (c.dual) return renderDual(c);
    const v = Number(params[c.key] ?? c.def);
    const trackClass =
      c.track === "temp"
        ? "temp"
        : c.track === "tint"
          ? "tint"
          : c.min < 0
            ? "bip"
            : "";
    return (
      <div className="ed-sld" key={c.key}>
        <div className="ed-sh">
          <span>{c.label}</span>
          <span
            className="ed-v"
            onClick={() => setParam(c.key, c.def)}
            title="点击归零"
          >
            {v > 0 && c.min < 0 ? "+" : ""}
            {Math.round(v)}
          </span>
        </div>
        <input
          type="range"
          className={trackClass}
          min={c.min}
          max={c.max}
          step={1}
          value={v}
          onChange={(e) => setParam(c.key, Number(e.target.value))}
        />
      </div>
    );
  };

  return (
    <div className="pmd-editor">
      <div className="ed-top">
        <span className="ed-brand">
          <b>✦</b> 核心精修
        </span>
        <span className="ed-sep" />
        <span className="ed-name">
          {activePhoto ? activePhoto.filename : "未选择照片"}
        </span>
        <span className="ed-grow" />
        <button
          className="ed-btn ghost"
          onClick={resetCurrent}
          disabled={!edited}
        >
          ⟲ 复位
        </button>
        <button
          className="ed-btn ghost"
          onMouseDown={() => setCompare(true)}
          onMouseUp={() => setCompare(false)}
          onMouseLeave={() => setCompare(false)}
          disabled={!edited}
          title="按住查看原图"
        >
          ◐ 对比
        </button>
        <span className="ed-zoom">
          <button
            className="ed-btn"
            onClick={() =>
              setZoom((z) => Math.max(0.5, +(z - 0.25).toFixed(2)))
            }
          >
            －
          </button>
          <span style={{ minWidth: 40, textAlign: "center" }}>
            {Math.round(zoom * 100)}%
          </span>
          <button
            className="ed-btn"
            onClick={() => setZoom((z) => Math.min(4, +(z + 0.25).toFixed(2)))}
          >
            ＋
          </button>
          <button className="ed-btn" onClick={() => setZoom(1)}>
            适应
          </button>
        </span>
        <span className="ed-sep" />
        <button
          className="ed-btn pri"
          onClick={() => void exportCurrent()}
          disabled={busy || activeId == null}
        >
          ⬇ 导出精修
        </button>
        <button className="ed-btn ghost" onClick={onClose}>
          ✕ 返回
        </button>
      </div>

      <div className="ed-body">
        {/* 缩略图列 */}
        <div className="ed-thumbs">
          <div className="sidebar-tools ed-th-tools">
            <input
              className="search"
              type="search"
              placeholder="搜索"
              aria-label="搜索待修照片"
              value={search}
              onChange={(event) => onSearchChange(event.target.value)}
            />
            <button
              className="album-add"
              type="button"
              title="导入到相薄文件"
              aria-label="导入相薄"
              onClick={onImport}
              disabled={importDisabled}
            >
              ＋
            </button>
          </div>
          <div className="ed-th-top">共 {list.length} 张 · 可编辑</div>
          <div className="ed-th-list">
            {list.length === 0 ? (
              <div className="ed-th-empty">没有匹配的照片</div>
            ) : (
              list.map((p, i) => (
                <div
                  key={p.id}
                  className={`ed-tcard ${p.id === activeId ? "sel" : ""}`}
                  onClick={() => setActiveId(p.id)}
                  title={p.filename}
                >
                  <img
                    src={imgUrl(port, "thumb", p.id)}
                    alt={p.filename}
                    loading="lazy"
                  />
                  <span className="ed-num">{i + 1}</span>
                  {hasEdits(paramsMap[p.id] ?? DEFAULTS) && (
                    <span className="ed-edited" />
                  )}
                </div>
              ))
            )}
          </div>
        </div>

        {/* 画布 */}
        <div className="ed-canvas">
          {activeId == null ? (
            <div className="ed-empty">请选择左侧照片开始精修</div>
          ) : (
            <>
              <img
                src={displayUrl}
                alt="预览"
                style={{
                  transform: `scale(${zoom})`,
                  transition: "transform .15s",
                }}
                draggable={false}
              />
              <div className="ed-cv-badge">
                <span style={{ color: "var(--accent)" }}>◇</span>
                {compare ? "原图" : edited ? "精修预览" : "原图（未调整）"}
              </div>
              {busy && (
                <div className="ed-spin">
                  <span className="ed-dot" />
                  本地引擎渲染中…
                </div>
              )}
              <div className="ed-cv-hint">
                {activeIndex + 1} / {list.length} · 滚轮/按钮缩放
              </div>
            </>
          )}
          {toast && <div className="ed-toast">{toast}</div>}
        </div>

        {/* 检视面板 */}
        <div className="ed-insp">
          <div className="ed-modetabs">
            <button
              className={mode === "portrait" ? "on" : ""}
              onClick={() => setMode("portrait")}
            >
              人像处理
            </button>
            <button
              className={mode === "color" ? "on" : ""}
              onClick={() => setMode("color")}
            >
              色彩调整
            </button>
          </div>
          <div className="ed-panel">
            {groups.map((g) => {
              const open = openGroups.has(g.id);
              return (
                <div className={`ed-acc ${open ? "open" : ""}`} key={g.id}>
                  <div className="ed-hd" onClick={() => toggleGroup(g.id)}>
                    <span>
                      {g.title}
                      {"beta" in g && g.beta ? (
                        <span className="ed-beta" style={{ marginLeft: 6 }}>
                          beta
                        </span>
                      ) : null}
                    </span>
                    <span className="ed-chev">▶</span>
                  </div>
                  <div className="ed-bd">
                    {g.kind === "sliders" && (
                      <>
                        {g.controls.map(renderSlider)}
                        {g.note && <div className="ed-note">{g.note}</div>}
                      </>
                    )}
                    {g.kind === "filter" && (
                      <>
                        <div className="ed-lutgrid">
                          {LUT_OPTIONS.map((o) => (
                            <div
                              key={o.value}
                              className={`ed-lut ${params.lut === o.value ? "on" : ""}`}
                              onClick={() => setParam("lut", o.value)}
                            >
                              <div
                                className="ed-lm"
                                style={{ background: o.css }}
                              />
                              <div className="ed-lt">{o.label}</div>
                            </div>
                          ))}
                        </div>
                        {renderSlider({
                          key: "lut_intensity",
                          label: "滤镜强度",
                          min: 0,
                          max: 100,
                          def: 100,
                        })}
                      </>
                    )}
                    {g.kind === "hsl" && (
                      <>
                        <div className="ed-subtabs">
                          <button
                            className={hslTab === "h" ? "on" : ""}
                            onClick={() => setHslTab("h")}
                          >
                            色相
                          </button>
                          <button
                            className={hslTab === "s" ? "on" : ""}
                            onClick={() => setHslTab("s")}
                          >
                            饱和度
                          </button>
                          <button
                            className={hslTab === "l" ? "on" : ""}
                            onClick={() => setHslTab("l")}
                          >
                            明亮度
                          </button>
                        </div>
                        {HSL_COLORS.map((c) =>
                          renderSlider({
                            key: `hsl_${c.key}_${hslTab}`,
                            label: c.label,
                            min: -100,
                            max: 100,
                            def: 0,
                          }),
                        )}
                      </>
                    )}
                    {g.kind === "makeup" && (
                      <>
                        {MAKEUP_ITEMS.map((m) => (
                          <div key={m.key} style={{ marginBottom: 4 }}>
                            {renderSlider({
                              key: m.key,
                              label: m.label,
                              min: 0,
                              max: 100,
                              def: 0,
                            })}
                            {m.colorKey && m.colors && (
                              <div className="ed-swatches">
                                {m.colors.map((col) => (
                                  <button
                                    key={col}
                                    className={`ed-swatch ${params[m.colorKey as string] === col ? "on" : ""}`}
                                    style={{ background: col }}
                                    onClick={() =>
                                      setParam(m.colorKey as string, col)
                                    }
                                    aria-label={col}
                                  />
                                ))}
                              </div>
                            )}
                          </div>
                        ))}
                        {g.note && <div className="ed-note">{g.note}</div>}
                      </>
                    )}
                  </div>
                </div>
              );
            })}
            <div className="ed-foot">
              <button
                className="ed-btn ghost"
                onClick={resetCurrent}
                disabled={!edited}
              >
                复位本张
              </button>
              <button
                className="ed-btn pri"
                onClick={() => void exportCurrent()}
                disabled={busy || activeId == null}
              >
                导出精修
              </button>
            </div>
          </div>
        </div>
      </div>

      <div className="ed-status">
        <span>
          <span className="gd" />
          本地 OpenCV 引擎 · 非破坏性
        </span>
        <span>{edited ? "已应用调整" : "原图"}</span>
        <span className="ed-grow" />
      </div>
    </div>
  );
}
