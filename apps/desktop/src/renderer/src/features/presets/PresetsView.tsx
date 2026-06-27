import { Fragment, useEffect, useMemo, useRef, useState } from "react";
import type {
  EditorRenderResult,
  ImportedPluginDto,
  ImportedPresetDto,
  PhotoDto,
  PresetBrand,
  PresetProfileDto,
  RetouchPluginSchema,
} from "@pixpilot/contracts";
import "./presets.css";

type Brand = PresetBrand;

interface Preset {
  id: string;
  brand: Brand;
  name: string;
  description: string;
  lut: "bright" | "cream" | "teal" | "retro" | "gray" | "cinematic";
  tone: Record<string, number | string>;
  swatch: string;
}

const PRESETS: Preset[] = [
  {
    id: "nikon-clear",
    brand: "尼康",
    name: "鲜明通透",
    description: "清晰高反差，适合自然与旅行",
    lut: "bright",
    tone: { contrast: 12, saturation: 8 },
    swatch: "#b8cfae",
  },
  {
    id: "nikon-portrait",
    brand: "尼康",
    name: "自然人像",
    description: "柔和肤色与自然层次",
    lut: "cream",
    tone: { contrast: -5, saturation: -3, highlights: -8 },
    swatch: "#d2b8a7",
  },
  {
    id: "nikon-flat",
    brand: "尼康",
    name: "平面低饱和",
    description: "保留高光与暗部细节",
    lut: "gray",
    tone: { contrast: -14, saturation: -16 },
    swatch: "#9ca49b",
  },
  {
    id: "nikon-landscape",
    brand: "尼康",
    name: "风景锐彩",
    description: "增强蓝绿与局部对比",
    lut: "teal",
    tone: { contrast: 16, saturation: 14 },
    swatch: "#4f8584",
  },
  {
    id: "canon-faithful",
    brand: "佳能",
    name: "忠实色彩",
    description: "中性还原，保留真实色彩",
    lut: "bright",
    tone: { contrast: 3, saturation: 2 },
    swatch: "#aeb8a0",
  },
  {
    id: "canon-portrait",
    brand: "佳能",
    name: "柔美人像",
    description: "温暖肤色与柔和高光",
    lut: "cream",
    tone: { temperature: 7, highlights: -12 },
    swatch: "#d7ad9d",
  },
  {
    id: "canon-fine",
    brand: "佳能",
    name: "精致细节",
    description: "细节清晰，色彩轻盈",
    lut: "bright",
    tone: { clarity: 10, saturation: 6 },
    swatch: "#c6c9ad",
  },
  {
    id: "canon-cinema",
    brand: "佳能",
    name: "电影暖调",
    description: "暖色高光与柔和阴影",
    lut: "cinematic",
    tone: { temperature: 9, contrast: 9 },
    swatch: "#9f7456",
  },
  {
    id: "sony-vivid",
    brand: "索尼",
    name: "创意鲜艳",
    description: "饱满色彩与明快反差",
    lut: "bright",
    tone: { saturation: 16, contrast: 10 },
    swatch: "#9cad62",
  },
  {
    id: "sony-portrait",
    brand: "索尼",
    name: "柔肤肖像",
    description: "清透肤色，轻柔质感",
    lut: "cream",
    tone: { skin_smooth: 8, highlights: -6 },
    swatch: "#d5afa0",
  },
  {
    id: "sony-teal",
    brand: "索尼",
    name: "青橙电影",
    description: "冷调阴影与温暖肤色",
    lut: "teal",
    tone: { contrast: 12, saturation: 5 },
    swatch: "#527c80",
  },
  {
    id: "sony-night",
    brand: "索尼",
    name: "夜景霓虹",
    description: "深邃暗部与浓郁色彩",
    lut: "cinematic",
    tone: { shadows: -10, saturation: 12 },
    swatch: "#474266",
  },
  {
    id: "fuji-provia",
    brand: "富士",
    name: "PROVIA 标准",
    description: "均衡自然的胶片色彩",
    lut: "bright",
    tone: { saturation: 5, contrast: 4 },
    swatch: "#91a887",
  },
  {
    id: "fuji-velvia",
    brand: "富士",
    name: "Velvia 鲜艳",
    description: "浓郁风景色与强烈反差",
    lut: "teal",
    tone: { saturation: 20, contrast: 15 },
    swatch: "#426f61",
  },
  {
    id: "fuji-classic",
    brand: "富士",
    name: "Classic Chrome",
    description: "克制色彩与纪实氛围",
    lut: "gray",
    tone: { saturation: -12, contrast: 8 },
    swatch: "#77786e",
  },
  {
    id: "fuji-nostalgic",
    brand: "富士",
    name: "Nostalgic Neg.",
    description: "琥珀高光与复古色调",
    lut: "retro",
    tone: { temperature: 8, saturation: -4 },
    swatch: "#a18162",
  },
];

const BRANDS: Brand[] = ["尼康", "佳能", "索尼", "富士", "未分类"];

const BRAND_SWATCH: Record<Brand, string> = {
  尼康: "#aec7a3",
  佳能: "#d5b2a2",
  索尼: "#5c587b",
  富士: "#9a7b5c",
  未分类: "#777b82",
};

const DETECTION_LABEL: Record<
  NonNullable<ImportedPresetDto["detected_by"]>,
  string
> = {
  extension: "按厂商格式识别",
  content: "按文件内容识别",
  filename: "按文件名识别",
  folder: "按目录识别",
  unknown: "待确认品牌",
};

interface AdjustmentControl {
  key: string;
  label: string;
  min: number;
  max: number;
  step: number;
  scale: number;
  group:
    | "basic"
    | "curves"
    | "lch"
    | "portrait"
    | "details"
    | "retouch"
    | "composition"
    | "lens";
}

const ADJUSTMENT_CONTROLS: AdjustmentControl[] = [
  // 顺序与尼康工坊「优化校准」高级设定一致：锐化组 → 对比度 → 亮部/阴影 → 白/黑电平 → 饱和度。
  {
    key: "quick_sharpen",
    label: "快速锐化",
    min: -2,
    max: 2,
    step: 0.1,
    scale: 24,
    group: "basic",
  },
  {
    key: "sharpen",
    label: "锐化",
    min: -3,
    max: 9,
    step: 0.1,
    scale: 9,
    group: "basic",
  },
  {
    key: "detail",
    label: "中等锐化",
    min: -5,
    max: 5,
    step: 0.1,
    scale: 12,
    group: "basic",
  },
  {
    key: "clarity",
    label: "清晰度",
    min: -5,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "basic",
  },
  {
    key: "contrast",
    label: "对比度",
    min: -3,
    max: 3,
    step: 0.05,
    scale: 33.333,
    group: "basic",
  },
  {
    key: "highlights",
    label: "亮部",
    min: -3,
    max: 3,
    step: 0.05,
    scale: 33.333,
    group: "basic",
  },
  {
    key: "shadows",
    label: "阴影",
    min: -3,
    max: 3,
    step: 0.05,
    scale: 33.333,
    group: "basic",
  },
  {
    key: "whites",
    label: "白电平",
    min: -3,
    max: 3,
    step: 0.05,
    scale: 33.333,
    group: "basic",
  },
  {
    key: "blacks",
    label: "黑电平",
    min: -3,
    max: 3,
    step: 0.05,
    scale: 33.333,
    group: "basic",
  },
  {
    key: "saturation",
    label: "饱和度",
    min: -3,
    max: 3,
    step: 0.05,
    scale: 33.333,
    group: "basic",
  },
  {
    key: "brightness",
    label: "亮度",
    min: -1.5,
    max: 1.5,
    step: 0.05,
    scale: 66.667,
    group: "basic",
  },
  {
    key: "hue",
    label: "色相",
    min: -3,
    max: 3,
    step: 0.05,
    scale: 10,
    group: "basic",
  },
  {
    key: "exposure",
    label: "曝光补偿",
    min: -3,
    max: 3,
    step: 0.05,
    scale: 33.333,
    group: "curves",
  },
  {
    key: "curve_hi",
    label: "高光",
    min: -5,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "curves",
  },
  {
    key: "curve_light",
    label: "亮调",
    min: -5,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "curves",
  },
  {
    key: "curve_dark",
    label: "暗调",
    min: -5,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "curves",
  },
  {
    key: "curve_shadow",
    label: "阴影",
    min: -5,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "curves",
  },
  {
    key: "temp",
    label: "色温",
    min: -5,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "lch",
  },
  {
    key: "tint",
    label: "色调",
    min: -5,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "lch",
  },
  {
    key: "vibrance",
    label: "自然饱和度",
    min: -5,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "lch",
  },
  {
    key: "whiten",
    label: "肤色提亮",
    min: 0,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "portrait",
  },
  {
    key: "ruddy",
    label: "红润",
    min: -5,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "portrait",
  },
  {
    key: "skin_surface",
    label: "皮肤柔和",
    min: 0,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "portrait",
  },
  {
    key: "eye_bright",
    label: "眼神增强",
    min: 0,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "portrait",
  },
  {
    key: "denoise",
    label: "降噪",
    min: 0,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "details",
  },
  {
    key: "grain",
    label: "颗粒",
    min: 0,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "details",
  },
  {
    key: "blemish",
    label: "修复瑕疵",
    min: 0,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "retouch",
  },
  {
    key: "dark_circle",
    label: "淡化黑眼圈",
    min: 0,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "retouch",
  },
  {
    key: "nasolabial",
    label: "淡化法令纹",
    min: 0,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "retouch",
  },
  {
    key: "rotate",
    label: "旋转/矫正",
    min: -10,
    max: 10,
    step: 0.1,
    scale: 1,
    group: "composition",
  },
  {
    key: "vignette",
    label: "暗角校正",
    min: -5,
    max: 5,
    step: 0.1,
    scale: 20,
    group: "lens",
  },
  {
    key: "distortion",
    label: "镜头畸变",
    min: -5,
    max: 5,
    step: 0.1,
    scale: 0.04,
    group: "lens",
  },
];

const INSPECTOR_MODULES: Array<{
  id: AdjustmentControl["group"] | "history";
  title: string;
}> = [
  { id: "basic", title: "基本编辑" },
  { id: "curves", title: "色阶和曲线" },
  { id: "lch", title: "明度、色度和色相调整" },
  { id: "portrait", title: "人像增强" },
  { id: "details", title: "调整详细信息" },
  { id: "retouch", title: "修整" },
  { id: "composition", title: "调整构图" },
  { id: "lens", title: "相机和镜头调整" },
  { id: "history", title: "变更记录" },
];

// 修图插件 schema（通用：slider/segment + 区块 On/Off；参照真实插件页面）—————————
interface PluginControl {
  key: string;
  label: string;
  type: "slider" | "segment";
  group: string;
  min?: number;
  max?: number;
  step?: number;
  unit?: string;
  def?: number;
  options?: { id: string; label: string; values: Record<string, number> }[];
}
interface PluginGroup {
  id: string;
  title: string;
  toggleKey?: string;
  defaultOn?: boolean;
  altToggle?: { key: string; on: string; off: string };
}
interface PluginPreset {
  id: string;
  name: string;
  values: Record<string, number>;
}
interface PluginSchema {
  title: string;
  groups: PluginGroup[];
  controls: PluginControl[];
  presets: PluginPreset[];
}

// 仅这些键是引擎真实修图参数；其余（mask_* 等）为页面保真控件，引擎忽略。
const ENGINE_RETOUCH_KEYS = new Set([
  "skin_hf",
  "skin_surface",
  "skin_lf",
  "skin_moist",
  "skin_temp",
  "skin_tint",
  "translucent",
  "sharpen",
  "whiten",
  "ruddy",
  "gloss",
  "blemish",
  "dark_circle",
  "nasolabial",
  "brightness",
  "contrast",
]);

// 通用修图插件页面（兜底：导入的非 Portraiture 插件）。
const RETOUCH_SCHEMA: PluginSchema = {
  title: "修图插件",
  groups: [
    { id: "smooth", title: "平滑", toggleKey: "on_smooth", defaultOn: true },
    { id: "enh", title: "增强", toggleKey: "on_enh", defaultOn: true },
  ],
  controls: [
    {
      key: "skin_hf",
      label: "磨皮",
      type: "slider",
      min: 0,
      max: 100,
      step: 1,
      def: 0,
      group: "smooth",
    },
    {
      key: "skin_surface",
      label: "表面柔化",
      type: "slider",
      min: 0,
      max: 100,
      step: 1,
      def: 0,
      group: "smooth",
    },
    {
      key: "blemish",
      label: "祛瑕疵",
      type: "slider",
      min: 0,
      max: 100,
      step: 1,
      def: 0,
      group: "smooth",
    },
    {
      key: "sharpen",
      label: "锐度",
      type: "slider",
      min: 0,
      max: 100,
      step: 1,
      def: 0,
      group: "enh",
    },
    {
      key: "whiten",
      label: "提亮",
      type: "slider",
      min: 0,
      max: 100,
      step: 1,
      def: 0,
      group: "enh",
    },
  ],
  presets: [{ id: "default", name: "默认", values: {} }],
};

const PLUGIN_SCHEMAS: Record<string, PluginSchema> = {
  retouch: RETOUCH_SCHEMA,
};

function externalSchema(schema: RetouchPluginSchema): PluginSchema {
  return {
    title: schema.title,
    groups: schema.groups.map((group) => ({
      id: group.id,
      title: group.title,
      toggleKey: group.toggle_key,
      defaultOn: group.default_on,
      altToggle: group.alternate_toggle,
    })),
    controls: schema.controls.map((control) => ({
      key: control.key,
      label: control.label,
      type: control.type,
      group: control.group,
      min: control.min,
      max: control.max,
      step: control.step,
      unit: control.unit,
      def: control.default,
      options: control.options,
    })),
    presets: schema.presets,
  };
}

function schemaForPlugin(item: ImportedPluginDto): PluginSchema {
  return item.schema
    ? externalSchema(item.schema)
    : (PLUGIN_SCHEMAS[item.kind] ?? RETOUCH_SCHEMA);
}

/** 控件值键 → 所属区块 id（含 segment 各档映射的引擎键），用于按区块 On/Off 过滤。 */
function buildKeyGroup(schema: PluginSchema): Record<string, string> {
  const map: Record<string, string> = {};
  for (const c of schema.controls) {
    if (c.type === "segment") {
      for (const opt of c.options ?? [])
        for (const k of Object.keys(opt.values)) map[k] = c.group;
    } else {
      map[c.key] = c.group;
    }
  }
  return map;
}

/** 取插件控件的初始值（区块默认 + 各 slider 默认 + segment 首档 + 预设覆盖）。 */
function initialPluginState(schema: PluginSchema): {
  params: Record<string, number>;
  toggles: Record<string, boolean>;
  segments: Record<string, string>;
} {
  const params: Record<string, number> = {};
  const toggles: Record<string, boolean> = {};
  const segments: Record<string, string> = {};
  for (const g of schema.groups) {
    if (g.toggleKey) toggles[g.toggleKey] = g.defaultOn ?? true;
    if (g.altToggle) toggles[g.altToggle.key] = false;
  }
  for (const c of schema.controls) {
    if (c.type === "segment") {
      const first = c.options?.[0];
      if (first) {
        segments[c.key] = first.id;
        Object.assign(params, first.values);
      }
    } else if (c.def != null) {
      params[c.key] = c.def;
    }
  }
  return { params, toggles, segments };
}

// 「基本编辑」二级模块（与尼康工坊一致）——————————————————————————————
const CM_MODES = ["颜色", "色相", "色度", "亮度"] as const;
const CM_BANDS = ["红", "橙", "黄", "绿", "青", "蓝", "紫", "品红"];
const CM_SWATCH = [
  "#d65b5b",
  "#d98b3d",
  "#d9c83d",
  "#5db85d",
  "#3dc8c8",
  "#3d7fd9",
  "#7f5dd9",
  "#d95dbf",
];
const CG_REGIONS = ["亮部", "中间色调", "阴影", "3向"] as const;
type CgRegion = "亮部" | "中间色调" | "阴影";
const CG_EDIT: CgRegion[] = ["亮部", "中间色调", "阴影"];
const DLIGHTING_LEVELS = ["关闭", "低", "标准", "高", "更高"] as const;
const DLIGHTING_AMOUNT: Record<string, number> = {
  关闭: 0,
  低: 20,
  标准: 35,
  高: 55,
  更高: 75,
};

interface CgValue {
  hue: number;
  chroma: number;
  light: number;
  blend: number;
  balance: number;
}
const emptyCg = (): CgValue => ({
  hue: 0,
  chroma: 0,
  light: 0,
  blend: 50,
  balance: 0,
});

/** 颜色分级色轮：拖动手柄设定色相(角度)与色度(半径)。 */
function ColorWheel({
  hue,
  chroma,
  onChange,
}: {
  hue: number;
  chroma: number;
  onChange: (hue: number, chroma: number) => void;
}): React.JSX.Element {
  const ref = useRef<HTMLDivElement>(null);
  const size = 132;
  const R = size / 2;
  const rr = (chroma / 100) * (R - 6);
  const hx = R + Math.cos((hue * Math.PI) / 180) * rr;
  const hy = R + Math.sin((hue * Math.PI) / 180) * rr;
  const pick = (event: React.PointerEvent): void => {
    const el = ref.current;
    if (!el) return;
    const rect = el.getBoundingClientRect();
    const dx = event.clientX - rect.left - R;
    const dy = event.clientY - rect.top - R;
    let ang = (Math.atan2(dy, dx) * 180) / Math.PI;
    if (ang < 0) ang += 360;
    const dist = Math.min(R - 6, Math.hypot(dx, dy));
    onChange(Math.round(ang), Math.round((dist / (R - 6)) * 100));
  };
  return (
    <div
      ref={ref}
      className="preset-wheel"
      style={{ width: size, height: size }}
      role="slider"
      aria-label="颜色分级色轮"
      aria-valuetext={`色相 ${hue}° 色度 ${chroma}`}
      tabIndex={0}
      onPointerDown={(event) => {
        (event.target as HTMLElement).setPointerCapture(event.pointerId);
        pick(event);
      }}
      onPointerMove={(event) => {
        if (event.buttons) pick(event);
      }}
    >
      <span className="preset-wheel-handle" style={{ left: hx, top: hy }} />
    </div>
  );
}

function photoUrl(
  port: number,
  kind: "thumb" | "original",
  id: number,
): string {
  return `http://127.0.0.1:${port}/${kind}/${id}`;
}

/** sRGB → HSL：h 为 0–360，s、l 为 0–100（供 MASKING 取色读数与映射回蒙版滑块）。 */
function rgbToHsl(
  r: number,
  g: number,
  b: number,
): { h: number; s: number; l: number } {
  const rn = r / 255,
    gn = g / 255,
    bn = b / 255;
  const max = Math.max(rn, gn, bn),
    min = Math.min(rn, gn, bn);
  const l = (max + min) / 2;
  let h = 0;
  let s = 0;
  if (max !== min) {
    const d = max - min;
    s = l > 0.5 ? d / (2 - max - min) : d / (max + min);
    if (max === rn) h = (gn - bn) / d + (gn < bn ? 6 : 0);
    else if (max === gn) h = (bn - rn) / d + 2;
    else h = (rn - gn) / d + 4;
    h *= 60;
  }
  return { h: Math.round(h), s: Math.round(s * 100), l: Math.round(l * 100) };
}

interface Props {
  photos: PhotoDto[];
  initialId: number | null;
  port: number;
}

export function PresetsView({
  photos,
  initialId,
  port,
}: Props): React.JSX.Element {
  const available = useMemo(
    () => photos.filter((photo) => photo.status !== "reject"),
    [photos],
  );
  const photoList = available.length ? available : photos;
  const [activeId, setActiveId] = useState<number | null>(
    initialId != null && photoList.some((photo) => photo.id === initialId)
      ? initialId
      : (photoList[0]?.id ?? null),
  );
  const [brand, setBrand] = useState<Brand>("尼康");
  const [presetId, setPresetId] = useState("");
  const [importedPresets, setImportedPresets] = useState<ImportedPresetDto[]>(
    [],
  );
  const [selectedImported, setSelectedImported] =
    useState<ImportedPresetDto | null>(null);
  const [presetSearch, setPresetSearch] = useState("");
  const [importing, setImporting] = useState(false);
  const [importMessage, setImportMessage] = useState<string | null>(null);
  const [intensity, setIntensity] = useState(100);
  const [panelOpen, setPanelOpen] = useState(true);
  const [compare, setCompare] = useState(false);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [spaceHeld, setSpaceHeld] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [exportMessage, setExportMessage] = useState<string | null>(null);
  const [renderedUrl, setRenderedUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [editingName, setEditingName] = useState("");
  const [profileInfo, setProfileInfo] = useState<PresetProfileDto | null>(null);
  const [profileLoading, setProfileLoading] = useState(false);
  const [inspectorTab, setInspectorTab] = useState<"adjust" | "plugin">(
    "adjust",
  );
  // 修图插件（参照 Portraiture）
  const [plugins, setPlugins] = useState<ImportedPluginDto[]>([]);
  const [activePlugin, setActivePlugin] = useState<ImportedPluginDto | null>(
    null,
  );
  const [pluginModalOpen, setPluginModalOpen] = useState(false);
  const [pluginParams, setPluginParams] = useState<Record<string, number>>({});
  const [pluginToggles, setPluginToggles] = useState<Record<string, boolean>>(
    {},
  );
  const [pluginSegments, setPluginSegments] = useState<Record<string, string>>(
    {},
  );
  const [pluginPresetId, setPluginPresetId] = useState("");
  const [pluginMessage, setPluginMessage] = useState<string | null>(null);
  const [pluginImporting, setPluginImporting] = useState(false);
  const [pluginLaunchingId, setPluginLaunchingId] = useState<string | null>(
    null,
  );
  const [pluginZoom, setPluginZoom] = useState(1);
  const [pluginMaskPreview, setPluginMaskPreview] = useState(false);
  const [pluginOutput, setPluginOutput] = useState<"same" | "new" | "mask">(
    "same",
  );
  // MASKING「Show Mask」取色管：显示模式 + 采样色（H/S/L 与 R/G/B）。
  const [maskShowMode, setMaskShowMode] = useState<
    "black" | "white" | "pick" | "pick-add"
  >("black");
  const [maskColor, setMaskColor] = useState<{
    r: number;
    g: number;
    b: number;
    h: number;
    s: number;
    l: number;
  } | null>(null);
  const [openModules, setOpenModules] = useState<Set<string>>(
    new Set(["basic"]),
  );
  const [adjustments, setAdjustments] = useState<Record<string, number>>({});
  // 基本编辑二级模块状态
  const [openSubs, setOpenSubs] = useState<Set<string>>(new Set());
  const [cmMode, setCmMode] = useState<(typeof CM_MODES)[number]>("颜色");
  const [cmBand, setCmBand] = useState(0);
  const [colorMixer, setColorMixer] = useState<number[][]>(() =>
    Array.from({ length: 8 }, () => [0, 0, 0]),
  );
  const [cgRegion, setCgRegion] = useState<(typeof CG_REGIONS)[number]>("亮部");
  const [colorGrading, setColorGrading] = useState<Record<CgRegion, CgValue>>({
    亮部: emptyCg(),
    中间色调: emptyCg(),
    阴影: emptyCg(),
  });
  const [wb, setWb] = useState({ temp: 5200, tint: 0 });
  const [exposureComp, setExposureComp] = useState(0);
  const [dlighting, setDlighting] =
    useState<(typeof DLIGHTING_LEVELS)[number]>("关闭");
  const [bc, setBc] = useState({
    brightness: 0,
    contrast: 0,
    saturation: 0,
    highlights: 0,
    shadows: 0,
    dlightingHS: 0,
  });
  const renderSeq = useRef(0);
  const panDragRef = useRef<{
    x: number;
    y: number;
    panX: number;
    panY: number;
  } | null>(null);

  const preset = PRESETS.find((item) => item.id === presetId) ?? null;
  // 导入预设走真实文件解析（引擎按 stored_path 解析该配置文件本身，解析失败再按品牌近似）；
  // 内置预设走既有的 tone + LUT 名参数。
  const renderParams = useMemo<Record<string, number | string>>(() => {
    const manual: Record<string, number> = {};
    for (const control of ADJUSTMENT_CONTROLS) {
      const value = adjustments[control.key] ?? 0;
      if (Math.abs(value) < 0.0001) continue;
      if (control.key === "quick_sharpen" || control.key === "sharpen") {
        manual.sharpen = (manual.sharpen ?? 0) + value * control.scale;
      } else {
        manual[control.key] = value * control.scale;
      }
    }
    // 基本编辑二级模块 → 引擎通用全局调整（ga_*），作用于任意预设之后。
    const ga: Record<string, number | string> = {};
    if (Math.abs(exposureComp) > 1e-4) ga.ga_exposure = exposureComp;
    if (Math.abs(wb.temp - 5200) > 0.5) ga.ga_wb_temp = wb.temp;
    if (Math.abs(wb.tint) > 1e-4) ga.ga_wb_tint = wb.tint;
    if (Math.abs(bc.brightness) > 1e-4) ga.ga_brightness = bc.brightness;
    if (Math.abs(bc.contrast) > 1e-4) ga.ga_contrast = bc.contrast;
    if (Math.abs(bc.saturation) > 1e-4) ga.ga_saturation = bc.saturation;
    if (Math.abs(bc.highlights) > 1e-4) ga.ga_highlights = bc.highlights;
    const shadowsTotal =
      bc.shadows + bc.dlightingHS + (DLIGHTING_AMOUNT[dlighting] ?? 0);
    if (Math.abs(shadowsTotal) > 1e-4) ga.ga_shadows = shadowsTotal;
    if (colorMixer.some((t) => t.some((v) => Math.abs(v) > 0.5)))
      ga.ga_color_mixer = JSON.stringify(colorMixer);
    const cg = [
      colorGrading["阴影"],
      colorGrading["中间色调"],
      colorGrading["亮部"],
    ].map((r) => [r.hue, r.chroma, r.light]);
    if (cg.some((t) => t.some((v) => Math.abs(v) > 0.5)))
      ga.ga_color_grading = JSON.stringify(cg);
    // 修图插件：仅把「引擎真实修图键」按区块 On/Off 过滤后合入渲染参数，应用到照片。
    if (activePlugin) {
      const schema = schemaForPlugin(activePlugin);
      const keyGroup = buildKeyGroup(schema);
      for (const [k, v] of Object.entries(pluginParams)) {
        if (!ENGINE_RETOUCH_KEYS.has(k) || Math.abs(v) <= 0.001) continue;
        const grp = schema.groups.find((g) => g.id === keyGroup[k]);
        if (grp?.toggleKey && pluginToggles[grp.toggleKey] === false) continue;
        ga[k] = v;
      }
    }
    if (selectedImported) {
      const params: Record<string, number | string> = {
        preset_format: selectedImported.format,
        preset_brand: selectedImported.brand,
        lut_intensity: intensity,
      };
      if (selectedImported.stored_path)
        params.preset_path = selectedImported.stored_path;
      // 尼康优化校准（精确解析）：把「预设真实值 + 滑块增量」作为绝对覆盖下发，实现动态调整。
      const isNikon = profileInfo?.features?.includes("尼康优化校准") ?? false;
      if (isNikon && profileInfo) {
        const v = profileInfo.values;
        const ov = (base: string, key: string): number =>
          (v[base] ?? 0) + (manual[key] ?? 0);
        params.nik_contrast = ov("contrast", "contrast");
        params.nik_highlights = ov("highlights", "highlights");
        params.nik_shadows = ov("shadows", "shadows");
        params.nik_white = ov("whites", "whites");
        params.nik_black = ov("blacks", "blacks");
        params.nik_saturation = ov("saturation", "saturation");
        return { ...params, ...ga };
      }
      return { ...params, ...manual, ...ga };
    }
    if (preset)
      return { look: preset.id, lut_intensity: intensity, ...manual, ...ga };
    return { ...manual, ...ga };
  }, [
    adjustments,
    selectedImported,
    preset,
    intensity,
    profileInfo,
    exposureComp,
    wb,
    bc,
    dlighting,
    colorMixer,
    colorGrading,
    pluginParams,
    pluginToggles,
    activePlugin,
  ]);
  const query = presetSearch.trim().toLowerCase();
  const visiblePresets = PRESETS.filter(
    (item) =>
      item.brand === brand &&
      (!query ||
        `${item.name} ${item.description}`.toLowerCase().includes(query)),
  );
  const visibleImported = importedPresets.filter(
    (item) =>
      item.brand === brand &&
      (!query || `${item.name} ${item.format}`.toLowerCase().includes(query)),
  );
  const activePhoto = photoList.find((photo) => photo.id === activeId);

  useEffect(() => {
    let alive = true;
    let retryTimer: number | null = null;
    const loadImported = async (attempt: number): Promise<void> => {
      try {
        const result = await window.api.listPresets();
        if (alive) setImportedPresets(result.presets);
      } catch (reason) {
        if (!alive) return;
        if (attempt < 3) {
          retryTimer = window.setTimeout(
            () => void loadImported(attempt + 1),
            250,
          );
        } else {
          setImportMessage(
            reason instanceof Error ? reason.message : "读取本地预设库失败",
          );
        }
      }
    };
    void loadImported(0);
    return () => {
      alive = false;
      if (retryTimer != null) window.clearTimeout(retryTimer);
    };
  }, []);

  useEffect(() => {
    let alive = true;
    setAdjustments({});
    resetBasicExtras();
    setProfileInfo(null);
    if (!selectedImported?.stored_path)
      return () => {
        alive = false;
      };
    setProfileLoading(true);
    void window.api
      .inspectPreset(selectedImported.id)
      .then((result) => {
        if (alive) setProfileInfo(result);
      })
      .catch((reason) => {
        if (alive)
          setImportMessage(
            reason instanceof Error ? reason.message : "读取预设调整项失败",
          );
      })
      .finally(() => {
        if (alive) setProfileLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [selectedImported]);

  useEffect(() => {
    if (
      (activeId == null || !photoList.some((photo) => photo.id === activeId)) &&
      photoList[0]
    ) {
      setActiveId(photoList[0].id);
    }
  }, [activeId, photoList]);

  useEffect(() => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  }, [activeId]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent): void => {
      if (event.code !== "Space" || event.repeat) return;
      const target = event.target;
      if (
        target instanceof HTMLInputElement ||
        target instanceof HTMLSelectElement ||
        target instanceof HTMLTextAreaElement
      )
        return;
      event.preventDefault();
      setSpaceHeld(true);
    };
    const onKeyUp = (event: KeyboardEvent): void => {
      if (event.code === "Space") setSpaceHeld(false);
    };
    const onBlur = (): void => setSpaceHeld(false);
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("keyup", onKeyUp);
    window.addEventListener("blur", onBlur);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("keyup", onKeyUp);
      window.removeEventListener("blur", onBlur);
    };
  }, []);

  useEffect(() => {
    if (activeId == null) return;
    const seq = ++renderSeq.current;
    if (Object.keys(renderParams).length === 0) {
      setRenderedUrl(null);
      setBusy(false);
      return;
    }
    setRenderedUrl(null);
    const timer = window.setTimeout(async () => {
      setBusy(true);
      setError(null);
      try {
        const result: EditorRenderResult = await window.api.editorRender({
          photo_id: activeId,
          params: renderParams,
        });
        if (seq === renderSeq.current)
          setRenderedUrl(`http://127.0.0.1:${port}${result.url}`);
      } catch (reason) {
        if (seq === renderSeq.current)
          setError(reason instanceof Error ? reason.message : "预设渲染失败");
      } finally {
        if (seq === renderSeq.current) setBusy(false);
      }
    }, 180);
    return () => window.clearTimeout(timer);
  }, [activeId, renderParams, port]);

  useEffect(() => {
    let alive = true;
    void window.api
      .listImportedPlugins()
      .then((result) => {
        if (alive) setPlugins(result.plugins);
      })
      .catch(() => {
        /* 列表读取失败时保持空，导入后会刷新 */
      });
    return () => {
      alive = false;
    };
  }, []);

  const pluginSchema = activePlugin ? schemaForPlugin(activePlugin) : null;

  const selectPlugin = (item: ImportedPluginDto): void => {
    if (item.adapter === "photoshop") {
      if (activeId == null) {
        setPluginMessage("请先选择一张照片");
        return;
      }
      setPluginLaunchingId(item.id);
      setPluginMessage("已在后台调起 Portraiture 4 面板，调整完成关闭面板即自动写回…");
      void window.api
        .launchPlugin({
          plugin_id: item.id,
          photo_id: activeId,
          params: renderParams,
        })
        .then((result) => {
          setPluginMessage(result.message);
          // Portraiture 结果写回后立即刷新编辑器预览，效果直接体现在项目中。
          if (result.result_url)
            setRenderedUrl(`http://127.0.0.1:${port}${result.result_url}`);
        })
        .catch((reason) =>
          setPluginMessage(
            reason instanceof Error ? reason.message : "Portraiture 4 调用失败",
          ),
        )
        .finally(() => setPluginLaunchingId(null));
      return;
    }
    const schema = schemaForPlugin(item);
    const init = initialPluginState(schema);
    setActivePlugin(item);
    setPluginPresetId(schema.presets[0]?.id ?? "");
    setPluginParams({ ...init.params });
    setPluginToggles({ ...init.toggles });
    setPluginSegments({ ...init.segments });
    setPluginZoom(1);
    setPluginMaskPreview(false);
    setPluginOutput("same");
    setMaskShowMode("black");
    setMaskColor(null);
    setPluginModalOpen(true);
  };
  const applyPluginPreset = (presetId: string): void => {
    if (!pluginSchema) return;
    const init = initialPluginState(pluginSchema);
    const found = pluginSchema.presets.find((p) => p.id === presetId);
    setPluginPresetId(presetId);
    setPluginParams({ ...init.params, ...(found?.values ?? {}) });
    setPluginToggles({ ...init.toggles });
    setPluginSegments({ ...init.segments });
  };
  const updatePluginParam = (key: string, value: number): void => {
    setPluginParams((cur) => ({ ...cur, [key]: value }));
  };
  const selectPluginSegment = (control: PluginControl, optId: string): void => {
    const opt = control.options?.find((o) => o.id === optId);
    if (!opt) return;
    setPluginSegments((cur) => ({ ...cur, [control.key]: optId }));
    setPluginParams((cur) => ({ ...cur, ...opt.values }));
  };
  const togglePluginGroup = (key: string): void => {
    setPluginToggles((cur) => ({ ...cur, [key]: !cur[key] }));
  };
  /** Show Mask 取色管：在预览/蒙版缩略图上单击采样像素，写入读数并映射回蒙版 Hue/Sat/Lum 滑块。 */
  const sampleMaskColor = (
    img: HTMLImageElement,
    clientX: number,
    clientY: number,
  ): void => {
    const rect = img.getBoundingClientRect();
    if (!img.naturalWidth || !img.naturalHeight || !rect.width || !rect.height)
      return;
    const sx = Math.min(
      img.naturalWidth - 1,
      Math.max(
        0,
        Math.floor(((clientX - rect.left) / rect.width) * img.naturalWidth),
      ),
    );
    const sy = Math.min(
      img.naturalHeight - 1,
      Math.max(
        0,
        Math.floor(((clientY - rect.top) / rect.height) * img.naturalHeight),
      ),
    );
    const canvas = document.createElement("canvas");
    canvas.width = 1;
    canvas.height = 1;
    const cx = canvas.getContext("2d");
    if (!cx) return;
    try {
      cx.drawImage(img, sx, sy, 1, 1, 0, 0, 1, 1);
      const [r, g, b] = cx.getImageData(0, 0, 1, 1).data;
      const { h, s, l } = rgbToHsl(r, g, b);
      setMaskColor({ r, g, b, h, s, l });
      // 选区基色 → 引擎不消费的蒙版保真键，仅驱动面板读数与滑块（与 Portraiture 取色行为一致）。
      updatePluginParam("mask_hue", Math.round((h / 360) * 255));
      updatePluginParam("mask_sat", s);
      updatePluginParam("mask_lum", Math.round((l / 100) * 255));
    } catch {
      setPluginMessage("取色失败：无法读取图像像素，请重试");
    }
  };
  const removePluginEffect = (): void => {
    setActivePlugin(null);
    setPluginParams({});
    setPluginToggles({});
    setPluginSegments({});
    setPluginPresetId("");
    setPluginModalOpen(false);
  };
  const importPluginFiles = async (): Promise<void> => {
    setPluginImporting(true);
    setPluginMessage(null);
    try {
      const result = await window.api.importPlugins();
      setPlugins(result.plugins);
      if (!result.canceled) {
        setPluginMessage(
          `已导入 ${result.imported} 个插件${result.skipped ? `，忽略 ${result.skipped} 个` : ""}`,
        );
      }
    } catch (reason) {
      setPluginMessage(
        reason instanceof Error ? reason.message : "插件导入失败",
      );
    } finally {
      setPluginImporting(false);
    }
  };
  const deletePluginItem = async (item: ImportedPluginDto): Promise<void> => {
    try {
      const result = await window.api.deletePlugin(item.id);
      setPlugins(result.plugins);
      if (activePlugin?.id === item.id) removePluginEffect();
    } catch (reason) {
      setPluginMessage(reason instanceof Error ? reason.message : "删除失败");
    }
  };

  const selectBrand = (nextBrand: Brand): void => {
    setBrand(nextBrand);
    setSelectedImported(null);
    setPresetId("");
    setIntensity(100);
  };

  const importPresetFiles = async (): Promise<void> => {
    setImporting(true);
    setImportMessage(null);
    try {
      const result = await window.api.importPresets();
      setImportedPresets(result.presets);
      if (!result.canceled) {
        setImportMessage(
          `已导入 ${result.imported} 个预设${result.skipped ? `，忽略 ${result.skipped} 个无关文件` : ""}`,
        );
      }
    } catch (reason) {
      setImportMessage(
        reason instanceof Error ? reason.message : "预设导入失败",
      );
    } finally {
      setImporting(false);
    }
  };

  const beginRename = (item: ImportedPresetDto): void => {
    setEditingId(item.id);
    setEditingName(item.name);
  };

  const commitRename = async (): Promise<void> => {
    const id = editingId;
    if (id == null) return;
    const next = editingName.trim();
    const current = importedPresets.find((item) => item.id === id);
    setEditingId(null);
    if (!next || !current || next === current.name) return;
    try {
      const result = await window.api.renamePreset(id, next);
      setImportedPresets(result.presets);
      setSelectedImported((prev) =>
        prev?.id === id
          ? (result.presets.find((item) => item.id === id) ?? null)
          : prev,
      );
    } catch (reason) {
      setImportMessage(reason instanceof Error ? reason.message : "重命名失败");
    }
  };

  const removePreset = async (item: ImportedPresetDto): Promise<void> => {
    try {
      const result = await window.api.deletePreset(item.id);
      setImportedPresets(result.presets);
      if (selectedImported?.id === item.id) setSelectedImported(null);
      if (editingId === item.id) setEditingId(null);
    } catch (reason) {
      setImportMessage(reason instanceof Error ? reason.message : "删除失败");
    }
  };

  const original = activeId == null ? "" : photoUrl(port, "original", activeId);
  const preview = renderedUrl ?? original;
  const hasEffect = Object.keys(renderParams).length > 0;
  const imageTransform = {
    transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
  };
  const updateAdjustment = (key: string, value: number): void => {
    setAdjustments((current) => ({ ...current, [key]: value }));
  };
  const resetBasicExtras = (): void => {
    setColorMixer(Array.from({ length: 8 }, () => [0, 0, 0]));
    setColorGrading({ 亮部: emptyCg(), 中间色调: emptyCg(), 阴影: emptyCg() });
    setWb({ temp: 5200, tint: 0 });
    setExposureComp(0);
    setDlighting("关闭");
    setBc({
      brightness: 0,
      contrast: 0,
      saturation: 0,
      highlights: 0,
      shadows: 0,
      dlightingHS: 0,
    });
  };
  const selectPresetValue = (value: string): void => {
    setExportMessage(null);
    setIntensity(100);
    if (!value) {
      setPresetId("");
      setSelectedImported(null);
      return;
    }
    const [kind, id] = value.split(":", 2);
    if (kind === "builtin") {
      const next = PRESETS.find((item) => item.id === id);
      if (!next) return;
      setBrand(next.brand);
      setPresetId(next.id);
      setSelectedImported(null);
    } else if (kind === "imported") {
      const next = importedPresets.find((item) => item.id === id);
      if (!next) return;
      setBrand(next.brand);
      setPresetId("");
      setSelectedImported(next);
    }
  };
  const currentPresetValue = selectedImported
    ? `imported:${selectedImported.id}`
    : preset
      ? `builtin:${preset.id}`
      : "";
  const resetToOriginal = (): void => {
    setPresetId("");
    setSelectedImported(null);
    setAdjustments({});
    resetBasicExtras();
    setIntensity(100);
    setCompare(false);
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setRenderedUrl(null);
    setExportMessage(null);
  };
  const changeZoom = (delta: number): void => {
    setZoom((current) =>
      Math.min(4, Math.max(0.25, Number((current + delta).toFixed(2)))),
    );
  };
  const setActualSize = (): void => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };
  const exportPresetResult = async (): Promise<void> => {
    if (activeId == null || Object.keys(renderParams).length === 0) return;
    setExporting(true);
    setExportMessage(null);
    setError(null);
    try {
      const result = await window.api.editorRender({
        photo_id: activeId,
        params: renderParams,
        export: true,
        export_folder: "预设调整",
      });
      setExportMessage(
        result.export_path ? `已导出：${result.export_path}` : "导出完成",
      );
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "导出失败");
    } finally {
      setExporting(false);
    }
  };
  const onCanvasPointerDown = (
    event: React.PointerEvent<HTMLDivElement>,
  ): void => {
    if (!spaceHeld) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    panDragRef.current = {
      x: event.clientX,
      y: event.clientY,
      panX: pan.x,
      panY: pan.y,
    };
  };
  const onCanvasPointerMove = (
    event: React.PointerEvent<HTMLDivElement>,
  ): void => {
    const drag = panDragRef.current;
    if (!drag || !spaceHeld) return;
    setPan({
      x: drag.panX + event.clientX - drag.x,
      y: drag.panY + event.clientY - drag.y,
    });
  };
  const onCanvasPointerUp = (
    event: React.PointerEvent<HTMLDivElement>,
  ): void => {
    if (panDragRef.current)
      event.currentTarget.releasePointerCapture(event.pointerId);
    panDragRef.current = null;
  };
  const toggleSub = (id: string): void => {
    setOpenSubs((current) => {
      const next = new Set(current);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };
  const toggleInspectorModule = (id: string): void => {
    setOpenModules((current) => {
      const next = new Set(current);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });
  };
  const renderAdjustmentGroup = (
    group: AdjustmentControl["group"],
  ): React.JSX.Element => (
    <div className="preset-adjustment-list">
      {ADJUSTMENT_CONTROLS.filter((control) => control.group === group).map(
        (control) => {
          const value = adjustments[control.key] ?? 0;
          const sourceKey =
            control.key === "detail" || control.key === "quick_sharpen"
              ? "sharpen"
              : control.key;
          const sourceValue = profileInfo?.values[sourceKey];
          return (
            <div className="preset-adjustment" key={control.key}>
              <div className="preset-adjustment-head">
                <span>
                  {control.label}
                  {sourceValue != null && (
                    <small>预设值 {Number(sourceValue.toFixed(2))}</small>
                  )}
                </span>
                <input
                  type="number"
                  min={control.min}
                  max={control.max}
                  step={control.step}
                  value={Number(value.toFixed(2))}
                  aria-label={`${control.label}数值`}
                  onChange={(event) =>
                    updateAdjustment(
                      control.key,
                      Math.max(
                        control.min,
                        Math.min(control.max, Number(event.target.value)),
                      ),
                    )
                  }
                />
              </div>
              <div className="preset-adjustment-range">
                <em>{control.min}</em>
                <input
                  type="range"
                  min={control.min}
                  max={control.max}
                  step={control.step}
                  value={value}
                  aria-label={control.label}
                  onChange={(event) =>
                    updateAdjustment(control.key, Number(event.target.value))
                  }
                />
                <em>{control.max}</em>
              </div>
            </div>
          );
        },
      )}
    </div>
  );

  // 基本编辑二级模块（与尼康工坊一致）：颜色混合器 / 颜色分级 / 白平衡 / 曝光补偿 / 动态 D-Lighting / 调整亮度和色彩。
  const subSlider = (
    key: string,
    label: string,
    value: number,
    min: number,
    max: number,
    step: number,
    onChange: (v: number) => void,
  ): React.JSX.Element => (
    <div className="preset-adjustment" key={key}>
      <div className="preset-adjustment-head">
        <span>{label}</span>
        <input
          type="number"
          min={min}
          max={max}
          step={step}
          value={Number(value.toFixed(2))}
          aria-label={`${label}数值`}
          onChange={(event) =>
            onChange(Math.max(min, Math.min(max, Number(event.target.value))))
          }
        />
      </div>
      <div className="preset-adjustment-range">
        <em>{min}</em>
        <input
          type="range"
          min={min}
          max={max}
          step={step}
          value={value}
          aria-label={label}
          onChange={(event) => onChange(Number(event.target.value))}
        />
        <em>{max}</em>
      </div>
    </div>
  );

  const subModule = (
    id: string,
    title: string,
    badge: boolean,
    body: React.JSX.Element,
  ): React.JSX.Element => {
    const open = openSubs.has(id);
    return (
      <section className={`preset-submodule ${open ? "open" : ""}`} key={id}>
        <button className="preset-subtitle" onClick={() => toggleSub(id)}>
          <span>
            {open ? "▾" : "▸"} {title}
          </span>
          {badge && <em>已调整</em>}
        </button>
        {open && <div className="preset-subbody">{body}</div>}
      </section>
    );
  };

  const setCmBandValue = (idx: number, value: number): void => {
    setColorMixer((current) =>
      current.map((triplet, i) =>
        i === cmBand ? triplet.map((x, j) => (j === idx ? value : x)) : triplet,
      ),
    );
  };
  const cgTargets: CgRegion[] = cgRegion === "3向" ? CG_EDIT : [cgRegion];
  const cgCur = colorGrading[cgRegion === "3向" ? "中间色调" : cgRegion];
  const setCg = (field: keyof CgValue, value: number): void => {
    setColorGrading((current) => {
      const next = { ...current };
      for (const r of cgTargets) next[r] = { ...next[r], [field]: value };
      return next;
    });
  };

  const renderBasicExtras = (): React.JSX.Element => (
    <div className="preset-submodule-list">
      {subModule(
        "cm",
        "颜色混合器",
        colorMixer.some((t) => t.some((v) => Math.abs(v) > 0.5)),
        <>
          <select
            className="preset-select"
            value={cmMode}
            onChange={(event) =>
              setCmMode(event.target.value as (typeof CM_MODES)[number])
            }
            aria-label="颜色混合器模式"
          >
            {CM_MODES.map((m) => (
              <option key={m}>{m}</option>
            ))}
          </select>
          <div className="preset-band-row">
            {CM_BANDS.map((b, i) => (
              <button
                key={b}
                className={`preset-band ${cmBand === i ? "on" : ""}`}
                style={{ background: CM_SWATCH[i] }}
                title={b}
                aria-label={b}
                onClick={() => setCmBand(i)}
              />
            ))}
          </div>
          {subSlider("cm-h", "色相", colorMixer[cmBand][0], -100, 100, 1, (v) =>
            setCmBandValue(0, v),
          )}
          {subSlider("cm-s", "色度", colorMixer[cmBand][1], -100, 100, 1, (v) =>
            setCmBandValue(1, v),
          )}
          {subSlider("cm-l", "亮度", colorMixer[cmBand][2], -100, 100, 1, (v) =>
            setCmBandValue(2, v),
          )}
        </>,
      )}
      {subModule(
        "cg",
        "颜色分级",
        CG_EDIT.some(
          (r) =>
            Math.abs(colorGrading[r].hue % 360) > 0.5 ||
            Math.abs(colorGrading[r].chroma) > 0.5 ||
            Math.abs(colorGrading[r].light) > 0.5,
        ),
        <>
          <select
            className="preset-select"
            value={cgRegion}
            onChange={(event) =>
              setCgRegion(event.target.value as (typeof CG_REGIONS)[number])
            }
            aria-label="颜色分级区域"
          >
            {CG_REGIONS.map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
          <ColorWheel
            hue={cgCur.hue}
            chroma={cgCur.chroma}
            onChange={(h, c) => {
              setCg("hue", h);
              setCg("chroma", c);
            }}
          />
          {subSlider("cg-h", "色相", cgCur.hue, 0, 359, 1, (v) =>
            setCg("hue", v),
          )}
          {subSlider("cg-c", "色度", cgCur.chroma, 0, 100, 1, (v) =>
            setCg("chroma", v),
          )}
          {subSlider("cg-l", "亮度", cgCur.light, -100, 100, 1, (v) =>
            setCg("light", v),
          )}
          {subSlider("cg-b", "混合", cgCur.blend, 0, 100, 1, (v) =>
            setCg("blend", v),
          )}
          {subSlider("cg-bal", "平衡", cgCur.balance, -100, 100, 1, (v) =>
            setCg("balance", v),
          )}
        </>,
      )}
      {subModule(
        "wb",
        "白平衡",
        Math.abs(wb.temp - 5200) > 0.5 || Math.abs(wb.tint) > 0.01,
        <>
          {subSlider("wb-t", "色温 (K)", wb.temp, 2500, 10000, 10, (v) =>
            setWb((s) => ({ ...s, temp: v })),
          )}
          {subSlider("wb-g", "调色 (M-G)", wb.tint, -12, 12, 0.5, (v) =>
            setWb((s) => ({ ...s, tint: v })),
          )}
        </>,
      )}
      {subModule(
        "exp",
        "曝光补偿",
        Math.abs(exposureComp) > 0.001,
        subSlider(
          "exp-v",
          "曝光补偿 (EV)",
          exposureComp,
          -5,
          5,
          0.05,
          setExposureComp,
        ),
      )}
      {subModule(
        "dl",
        "动态 D-Lighting",
        dlighting !== "关闭",
        <select
          className="preset-select"
          value={dlighting}
          onChange={(event) =>
            setDlighting(
              event.target.value as (typeof DLIGHTING_LEVELS)[number],
            )
          }
          aria-label="动态 D-Lighting"
        >
          {DLIGHTING_LEVELS.map((l) => (
            <option key={l}>{l}</option>
          ))}
        </select>,
      )}
      {subModule(
        "bc",
        "调整亮度和色彩",
        Object.values(bc).some((v) => Math.abs(v) > 0.5),
        <>
          {subSlider("bc-br", "亮度", bc.brightness, -100, 100, 1, (v) =>
            setBc((s) => ({ ...s, brightness: v })),
          )}
          {subSlider("bc-ct", "对比度", bc.contrast, -100, 100, 1, (v) =>
            setBc((s) => ({ ...s, contrast: v })),
          )}
          {subSlider("bc-sa", "饱和度", bc.saturation, -100, 100, 1, (v) =>
            setBc((s) => ({ ...s, saturation: v })),
          )}
          {subSlider("bc-hi", "高光", bc.highlights, 0, 100, 1, (v) =>
            setBc((s) => ({ ...s, highlights: v })),
          )}
          {subSlider("bc-sh", "暗部", bc.shadows, 0, 100, 1, (v) =>
            setBc((s) => ({ ...s, shadows: v })),
          )}
          {subSlider("bc-hs", "D-Lighting HS", bc.dlightingHS, 0, 100, 1, (v) =>
            setBc((s) => ({ ...s, dlightingHS: v })),
          )}
        </>,
      )}
    </div>
  );

  // Portraiture MASKING「Show Mask」区：显示模式切换 + 蒙版缩略图 + 取色读数（H/S/L、R/G/B）。
  const renderMaskPicker = (): React.JSX.Element => {
    const swatch = maskColor
      ? `rgb(${maskColor.r}, ${maskColor.g}, ${maskColor.b})`
      : "#000";
    const picking = maskShowMode === "pick" || maskShowMode === "pick-add";
    const dropper = (
      <svg viewBox="0 0 16 16" width="13" height="13" aria-hidden="true">
        <path
          d="M11.5 1.5a2 2 0 0 1 2.9 2.8l-1.4 1.4-2.8-2.8 1.3-1.4zM9.4 3.6l2.8 2.8-6 6H3.5v-2.6l5.9-6.2z"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.2"
          strokeLinejoin="round"
        />
      </svg>
    );
    return (
      <div className="plg-mask-picker">
        <div className="plg-mask-modes">
          <span className="plg-mask-caption">Show Mask</span>
          <button
            className={`plg-mask-chip black ${maskShowMode === "black" ? "on" : ""}`}
            title="在黑底上显示蒙版"
            aria-label="黑底蒙版"
            onClick={() => {
              setMaskShowMode("black");
              setPluginMaskPreview(true);
            }}
          />
          <button
            className={`plg-mask-chip white ${maskShowMode === "white" ? "on" : ""}`}
            title="在白底上显示蒙版"
            aria-label="白底蒙版"
            onClick={() => {
              setMaskShowMode("white");
              setPluginMaskPreview(true);
            }}
          />
          <button
            className={`plg-mask-chip pick ${maskShowMode === "pick" ? "on" : ""}`}
            title="取色管：在缩略图上单击采样基色"
            aria-label="取色管"
            onClick={() => setMaskShowMode("pick")}
          >
            {dropper}
          </button>
          <button
            className={`plg-mask-chip pick-add ${maskShowMode === "pick-add" ? "on" : ""}`}
            title="取色管（加入选区）"
            aria-label="取色管加入选区"
            onClick={() => setMaskShowMode("pick-add")}
          >
            {dropper}
            <i className="plg-mask-plus">＋</i>
          </button>
        </div>
        <div className="plg-mask-readout">
          <div
            className={`plg-mask-thumb ${maskShowMode} ${picking ? "picking" : ""}`}
            data-hint={picking ? "单击取色" : ""}
          >
            {activeId != null && (
              <img
                src={preview}
                alt="蒙版预览"
                crossOrigin="anonymous"
                onClick={(event) => {
                  if (picking)
                    sampleMaskColor(
                      event.currentTarget,
                      event.clientX,
                      event.clientY,
                    );
                }}
              />
            )}
          </div>
          <div className="plg-mask-values">
            <span className="plg-mask-swatch" style={{ background: swatch }} />
            <dl className="plg-mask-hsl">
              <div>
                <dt>H</dt>
                <dd>{maskColor ? maskColor.h : "—"}</dd>
              </div>
              <div>
                <dt>S</dt>
                <dd>{maskColor ? maskColor.s : "—"}</dd>
              </div>
              <div>
                <dt>L</dt>
                <dd>{maskColor ? maskColor.l : "—"}</dd>
              </div>
            </dl>
            <dl className="plg-mask-rgb">
              <div>
                <dt>R</dt>
                <dd>{maskColor ? maskColor.r : "—"}</dd>
              </div>
              <div>
                <dt>G</dt>
                <dd>{maskColor ? maskColor.g : "—"}</dd>
              </div>
              <div>
                <dt>B</dt>
                <dd>{maskColor ? maskColor.b : "—"}</dd>
              </div>
            </dl>
          </div>
        </div>
      </div>
    );
  };

  return (
    <section
      className={`preset-workspace ${panelOpen ? "panel-open" : "panel-closed"}`}
    >
      <aside className="preset-library">
        <header>
          <div>
            <span className="preset-mark">◉</span>
            <b>滤镜预设</b>
          </div>
          <small>{PRESETS.length + importedPresets.length} 个预设</small>
        </header>
        <div className="preset-tools">
          <input
            value={presetSearch}
            onChange={(event) => setPresetSearch(event.target.value)}
            placeholder="搜索预设"
            aria-label="搜索预设"
          />
          <button
            onClick={() => void importPresetFiles()}
            disabled={importing}
            title="导入 NCP/NP2/NP3、PF2/PF3/CFF、CUBE/3DL/LUT/LOOK/CSP 或 ZIP"
            aria-label="导入预设"
          >
            {importing ? "…" : "＋"}
          </button>
        </div>
        <div className="preset-brand-tabs">
          {BRANDS.map((item) => (
            <button
              key={item}
              className={brand === item ? "on" : ""}
              onClick={() => selectBrand(item)}
            >
              {item}
            </button>
          ))}
        </div>
        <div className="preset-list">
          {importMessage && (
            <div className="preset-import-message">{importMessage}</div>
          )}
          {visibleImported.map((item) => (
            <div
              key={item.id}
              className={`preset-item ${selectedImported?.id === item.id ? "on imported" : "imported"}`}
              role="button"
              tabIndex={0}
              onClick={() => {
                setBrand(item.brand);
                setPresetId("");
                setSelectedImported(item);
                setIntensity(100);
              }}
              onKeyDown={(event) => {
                if (editingId === item.id) return;
                if (event.key === "Enter" || event.key === " ") {
                  event.preventDefault();
                  setBrand(item.brand);
                  setPresetId("");
                  setSelectedImported(item);
                  setIntensity(100);
                }
              }}
            >
              <span
                className="preset-swatch preset-file-swatch"
                style={{ background: BRAND_SWATCH[item.brand] }}
              >
                <b>.{item.format}</b>
              </span>
              <span>
                {editingId === item.id ? (
                  <input
                    className="preset-rename"
                    value={editingName}
                    autoFocus
                    aria-label="重命名预设"
                    onClick={(event) => event.stopPropagation()}
                    onChange={(event) => setEditingName(event.target.value)}
                    onBlur={() => void commitRename()}
                    onKeyDown={(event) => {
                      event.stopPropagation();
                      if (event.key === "Enter") void commitRename();
                      else if (event.key === "Escape") setEditingId(null);
                    }}
                  />
                ) : (
                  <b
                    className="preset-name-edit"
                    title="点击重命名"
                    onClick={(event) => {
                      event.stopPropagation();
                      beginRename(item);
                    }}
                  >
                    {item.name}
                  </b>
                )}
                <small>
                  {item.source_archive
                    ? `来自 ${item.source_archive}`
                    : DETECTION_LABEL[item.detected_by ?? "unknown"]}
                </small>
              </span>
              {selectedImported?.id === item.id ? (
                <i>✓</i>
              ) : (
                <i className="preset-imported-tag">导入</i>
              )}
              <button
                className="preset-delete"
                title="删除此预设"
                aria-label={`删除 ${item.name}`}
                onClick={(event) => {
                  event.stopPropagation();
                  void removePreset(item);
                }}
              >
                ✕
              </button>
            </div>
          ))}
          {visiblePresets.map((item) => (
            <button
              key={item.id}
              className={!selectedImported && presetId === item.id ? "on" : ""}
              onClick={() => {
                setSelectedImported(null);
                setPresetId(item.id);
                setIntensity(100);
              }}
            >
              <span
                className="preset-swatch"
                style={{ background: item.swatch }}
              />
              <span>
                <b>{item.name}</b>
                <small>{item.description}</small>
              </span>
              {!selectedImported && presetId === item.id && <i>✓</i>}
            </button>
          ))}
          {visibleImported.length === 0 && visiblePresets.length === 0 && (
            <div className="preset-list-empty">没有匹配的预设</div>
          )}
        </div>
      </aside>

      <main className="preset-stage">
        <div
          className={`preset-canvas ${spaceHeld ? "hand-active" : ""} ${compare ? "compare-on" : ""}`}
          onPointerDown={onCanvasPointerDown}
          onPointerMove={onCanvasPointerMove}
          onPointerUp={onCanvasPointerUp}
          onPointerCancel={() => {
            panDragRef.current = null;
          }}
        >
          {activeId == null ? (
            <div className="preset-empty">导入并选择照片后即可预览预设</div>
          ) : compare ? (
            <div className="preset-compare-view">
              <div>
                <span>原始</span>
                <img
                  src={original}
                  alt="原始图片"
                  style={imageTransform}
                  draggable={false}
                />
              </div>
              <div>
                <span>已调整</span>
                <img
                  src={preview}
                  alt="已调整图片"
                  style={imageTransform}
                  draggable={false}
                />
              </div>
            </div>
          ) : (
            <img
              src={preview}
              alt={activePhoto?.filename ?? "预设预览"}
              style={imageTransform}
              draggable={false}
            />
          )}
          <div className="preset-topline">
            <span>{activePhoto?.filename ?? "未选择照片"}</span>
            <div className="preset-view-tools">
              <button
                onClick={resetToOriginal}
                disabled={!hasEffect}
                title="恢复原始图片"
              >
                ↶ 复位
              </button>
              <button
                className={compare ? "on" : ""}
                onClick={() => setCompare((value) => !value)}
                disabled={!hasEffect}
              >
                ◫ 对比
              </button>
              <button
                onClick={() => changeZoom(-0.25)}
                disabled={zoom <= 0.25}
                aria-label="缩小图片"
              >
                −
              </button>
              <button
                className="preset-zoom-value"
                onClick={setActualSize}
                title="按 100% 显示"
              >
                {Math.round(zoom * 100)}%
              </button>
              <button
                onClick={() => changeZoom(0.25)}
                disabled={zoom >= 4}
                aria-label="放大图片"
              >
                ＋
              </button>
              <button
                onClick={() => void exportPresetResult()}
                disabled={!hasEffect || activeId == null || exporting}
              >
                ⇩ {exporting ? "导出中…" : "导出"}
              </button>
            </div>
          </div>
          {busy && (
            <div className="preset-rendering">
              <span />
              正在应用 {selectedImported?.name ?? preset?.name ?? "调整"}…
            </div>
          )}
          {error && <div className="preset-error">{error}</div>}
          {exportMessage && (
            <div className="preset-export-message">{exportMessage}</div>
          )}
          {spaceHeld && (
            <div className="preset-hand-hint">抓手模式 · 拖动图片</div>
          )}
        </div>
        <div className="preset-filmstrip">
          {photoList.map((photo, index) => (
            <button
              key={photo.id}
              className={photo.id === activeId ? "on" : ""}
              onClick={() => setActiveId(photo.id)}
              title={photo.filename}
            >
              <img
                src={photoUrl(port, "thumb", photo.id)}
                alt=""
                loading="lazy"
              />
              <small>{photo.filename}</small>
              <i>{index + 1}</i>
            </button>
          ))}
        </div>
      </main>

      <button
        className="preset-panel-toggle"
        onClick={() => setPanelOpen((value) => !value)}
        title={panelOpen ? "收起预设面板" : "展开预设面板"}
        aria-label={panelOpen ? "收起预设面板" : "展开预设面板"}
        aria-expanded={panelOpen}
      >
        {panelOpen ? "›" : "‹"}
      </button>

      <aside className="preset-inspector" aria-hidden={!panelOpen}>
        <div className="preset-inspector-tabs">
          <button
            className={inspectorTab === "adjust" ? "on" : ""}
            onClick={() => setInspectorTab("adjust")}
          >
            调整
          </button>
          <button
            className={inspectorTab === "plugin" ? "on" : ""}
            onClick={() => setInspectorTab("plugin")}
          >
            插件
          </button>
        </div>
        <header>
          <div>
            <small>
              {selectedImported
                ? `${selectedImported.format.toUpperCase()} · ${profileInfo?.source === "exact" ? "精确解析" : "兼容模式"}`
                : preset
                  ? `${preset.brand}色彩预设`
                  : "尚未选择预设"}
            </small>
            <h2>{selectedImported?.name ?? preset?.name ?? "原始图片"}</h2>
          </div>
          <span
            style={{
              background: selectedImported
                ? BRAND_SWATCH[selectedImported.brand]
                : (preset?.swatch ?? "#4a4a50"),
            }}
          />
        </header>
        {inspectorTab === "adjust" ? (
          <>
            <div className="preset-profile-selectors">
              <label>
                当前预设
                <select
                  className="preset-current-select"
                  value={currentPresetValue}
                  onChange={(event) => selectPresetValue(event.target.value)}
                  aria-label="当前预设"
                >
                  <option value="">未选择预设</option>
                  <optgroup label="内置预设">
                    {PRESETS.map((item) => (
                      <option key={item.id} value={`builtin:${item.id}`}>
                        {item.brand} · {item.name}
                      </option>
                    ))}
                  </optgroup>
                  {importedPresets.length > 0 && (
                    <optgroup label="已导入预设">
                      {importedPresets.map((item) => (
                        <option key={item.id} value={`imported:${item.id}`}>
                          {item.brand} · {item.name}
                        </option>
                      ))}
                    </optgroup>
                  )}
                </select>
              </label>
            </div>
            <div className="preset-strength">
              <div className="preset-control-head">
                <label htmlFor="preset-intensity">预设强度</label>
                <output>{intensity}%</output>
              </div>
              <input
                id="preset-intensity"
                type="range"
                min="0"
                max="100"
                value={intensity}
                disabled={!preset && !selectedImported}
                onChange={(event) => setIntensity(Number(event.target.value))}
              />
            </div>
            {profileLoading && (
              <div className="preset-profile-loading">正在读取预设调整项…</div>
            )}
            <div className="preset-module-list">
              {INSPECTOR_MODULES.map((module) => {
                const open = openModules.has(module.id);
                const moduleControls = ADJUSTMENT_CONTROLS.filter(
                  (control) => control.group === module.id,
                );
                const changed = moduleControls.some(
                  (control) => Math.abs(adjustments[control.key] ?? 0) > 0.001,
                );
                return (
                  <section
                    className={`preset-module ${open ? "open" : ""}`}
                    key={module.id}
                  >
                    <button
                      className="preset-section-title"
                      onClick={() => toggleInspectorModule(module.id)}
                    >
                      <span>
                        {open ? "▾" : "▸"} {module.title}
                      </span>
                      <em>{changed ? "已调整" : ""}</em>
                    </button>
                    {open && module.id !== "history" && (
                      <div className="preset-section-body">
                        {renderAdjustmentGroup(module.id)}
                        {module.id === "basic" && renderBasicExtras()}
                      </div>
                    )}
                    {open && module.id === "history" && (
                      <div className="preset-history">
                        <div>
                          <i />
                          已应用预设：
                          {selectedImported?.name ?? preset?.name ?? "无"}
                        </div>
                        {ADJUSTMENT_CONTROLS.filter(
                          (control) =>
                            Math.abs(adjustments[control.key] ?? 0) > 0.001,
                        ).map((control) => (
                          <div key={control.key}>
                            <i />
                            {control.label}{" "}
                            {Number((adjustments[control.key] ?? 0).toFixed(2))}
                          </div>
                        ))}
                        {!Object.values(adjustments).some(
                          (value) => Math.abs(value) > 0.001,
                        ) && <small>暂无手动调整</small>}
                      </div>
                    )}
                  </section>
                );
              })}
            </div>
            <button
              className="preset-reset"
              onClick={() => {
                setAdjustments({});
                resetBasicExtras();
                setIntensity(100);
              }}
            >
              重设全部调整
            </button>
          </>
        ) : (
          <div className="preset-plugin-panel">
            <div className="preset-tools">
              <span className="preset-plugin-hint">修图插件</span>
              <button
                onClick={() => void importPluginFiles()}
                disabled={pluginImporting}
                title="导入插件（如 Portraiture Installer）"
                aria-label="导入插件"
              >
                {pluginImporting ? "…" : "＋"}
              </button>
            </div>
            {pluginMessage && (
              <div className="preset-import-message">{pluginMessage}</div>
            )}
            <div className="preset-plugin-list">
              {plugins.map((item) => (
                <div
                  key={item.id}
                  className={`preset-plugin-item ${activePlugin?.id === item.id ? "on" : ""}`}
                  role="button"
                  tabIndex={0}
                  onClick={() => selectPlugin(item)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter" || event.key === " ") {
                      event.preventDefault();
                      selectPlugin(item);
                    }
                  }}
                >
                  <span className="preset-plugin-icon">◈</span>
                  <span>
                    <b>{item.name}</b>
                    <small>
                      {item.vendor ? `${item.vendor} · ` : ""}
                      {item.source ?? "已导入"}
                      {item.managed ? " · 应用托管" : ""}
                      {item.adapter === "photoshop" ? " · Adobe 8BFM" : ""}
                      {item.signature === "valid"
                        ? " · 已验证"
                        : item.signature === "invalid"
                          ? " · 签名异常"
                          : ""}
                    </small>
                  </span>
                  {pluginLaunchingId === item.id ? (
                    <i>…</i>
                  ) : activePlugin?.id === item.id ? (
                    <i>✓</i>
                  ) : null}
                  {!item.builtin && (
                    <button
                      className="preset-delete"
                      title="删除此插件"
                      aria-label={`删除 ${item.name}`}
                      onClick={(event) => {
                        event.stopPropagation();
                        void deletePluginItem(item);
                      }}
                    >
                      ✕
                    </button>
                  )}
                </div>
              ))}
              {plugins.length === 0 && (
                <div className="preset-list-empty">点击右上角 ＋ 导入插件</div>
              )}
            </div>
            {activePlugin && (
              <div className="preset-plugin-active">
                <p>
                  已应用 <b>{activePlugin.name}</b> 到当前照片。
                </p>
                <dl className="preset-plugin-info">
                  <div>
                    <dt>名称</dt>
                    <dd>{activePlugin.name}</dd>
                  </div>
                  <div>
                    <dt>类型</dt>
                    <dd>
                      {activePlugin.kind === "portraiture"
                        ? "Portraiture 人像磨皮"
                        : "通用修图"}
                    </dd>
                  </div>
                  {activePlugin.vendor && (
                    <div>
                      <dt>厂商</dt>
                      <dd>{activePlugin.vendor}</dd>
                    </div>
                  )}
                  {activePlugin.format && (
                    <div>
                      <dt>格式</dt>
                      <dd>.{activePlugin.format}</dd>
                    </div>
                  )}
                  {activePlugin.adapter && (
                    <div>
                      <dt>适配器</dt>
                      <dd>{activePlugin.adapter}</dd>
                    </div>
                  )}
                  <div>
                    <dt>签名</dt>
                    <dd>
                      {activePlugin.signature === "valid"
                        ? "已验证"
                        : activePlugin.signature === "invalid"
                          ? "签名异常"
                          : activePlugin.signature === "unsigned"
                            ? "未签名"
                            : "未校验"}
                    </dd>
                  </div>
                  {activePlugin.bundle_identifier && (
                    <div>
                      <dt>标识</dt>
                      <dd>{activePlugin.bundle_identifier}</dd>
                    </div>
                  )}
                  <div>
                    <dt>存储</dt>
                    <dd>
                      {activePlugin.managed ? "应用托管副本" : "引用原位置"}
                    </dd>
                  </div>
                  {activePlugin.source && (
                    <div>
                      <dt>来源</dt>
                      <dd
                        title={
                          activePlugin.original_source_path ??
                          activePlugin.source_path ??
                          activePlugin.source
                        }
                      >
                        {activePlugin.source}
                      </dd>
                    </div>
                  )}
                  <div>
                    <dt>导入于</dt>
                    <dd>
                      {new Date(activePlugin.imported_at).toLocaleString(
                        "zh-CN",
                      )}
                    </dd>
                  </div>
                </dl>
                <div className="preset-plugin-actions">
                  <button onClick={() => setPluginModalOpen(true)}>
                    打开调整面板
                  </button>
                  <button className="ghost" onClick={removePluginEffect}>
                    移除效果
                  </button>
                </div>
              </div>
            )}
            <div className="preset-tip">
              Portraiture 由 Photoshop 在后台作为真实插件宿主运行；未安装
              Photoshop 或 Portraiture 时会明确提示。C++/Manifest 插件继续由
              PixPilot 原生运行。
            </div>
          </div>
        )}
      </aside>

      {pluginModalOpen && activePlugin && pluginSchema && (
        <div
          className="preset-modal-mask"
          role="dialog"
          aria-modal="true"
          aria-label={`${pluginSchema.title} 调整`}
          onClick={() => setPluginModalOpen(false)}
        >
          <div
            className="plg-modal"
            onClick={(event) => event.stopPropagation()}
          >
            <header className="plg-titlebar">
              <div className="plg-preset">
                <span>PRESET</span>
                <select
                  value={pluginPresetId}
                  onChange={(event) => applyPluginPreset(event.target.value)}
                  aria-label="插件预设"
                >
                  {pluginSchema.presets.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </div>
              <h2 className="plg-title">{pluginSchema.title}</h2>
              <div className="plg-titlebar-actions">
                <button className="plg-cancel" onClick={removePluginEffect}>
                  CANCEL
                </button>
                <button
                  className="plg-ok"
                  onClick={() => setPluginModalOpen(false)}
                >
                  OK
                </button>
              </div>
            </header>
            <div className="plg-layout">
              <aside className="plg-body">
                {pluginSchema.groups.map((group) => {
                  const on = group.toggleKey
                    ? pluginToggles[group.toggleKey] !== false
                    : true;
                  const controls = pluginSchema.controls.filter(
                    (c) => c.group === group.id,
                  );
                  return (
                    <section
                      className={`plg-group ${on ? "" : "off"}`}
                      key={group.id}
                    >
                      <div className="plg-group-head">
                        <span className="plg-group-title">▾ {group.title}</span>
                        {group.altToggle && (
                          <button
                            className="plg-pill"
                            onClick={() =>
                              togglePluginGroup(group.altToggle!.key)
                            }
                          >
                            {pluginToggles[group.altToggle.key]
                              ? group.altToggle.on
                              : group.altToggle.off}
                          </button>
                        )}
                        {group.toggleKey && (
                          <button
                            className={`plg-onoff ${on ? "on" : ""}`}
                            aria-pressed={on}
                            onClick={() => togglePluginGroup(group.toggleKey!)}
                          >
                            On
                          </button>
                        )}
                      </div>
                      {controls.map((c) => {
                        // MASKING：在 Hue 之前插入「Show Mask」取色区（与 Portraiture 面板顺序一致）。
                        const picker =
                          group.id === "mask" && c.key === "mask_hue"
                            ? renderMaskPicker()
                            : null;
                        if (c.type === "segment") {
                          return (
                            <Fragment key={c.key}>
                              {picker}
                              <div
                                className="plg-segment"
                                role="group"
                                aria-label={c.label}
                              >
                                {c.options?.map((opt) => (
                                  <button
                                    key={opt.id}
                                    className={
                                      pluginSegments[c.key] === opt.id
                                        ? "on"
                                        : ""
                                    }
                                    disabled={!on}
                                    onClick={() =>
                                      selectPluginSegment(c, opt.id)
                                    }
                                  >
                                    {opt.label}
                                  </button>
                                ))}
                              </div>
                            </Fragment>
                          );
                        }
                        const value = pluginParams[c.key] ?? c.def ?? 0;
                        return (
                          <Fragment key={c.key}>
                            {picker}
                            <div className="plg-row">
                              <label>{c.label}</label>
                              <input
                                type="range"
                                min={c.min}
                                max={c.max}
                                step={c.step}
                                value={value}
                                disabled={!on}
                                aria-label={c.label}
                                onChange={(event) =>
                                  updatePluginParam(
                                    c.key,
                                    Number(event.target.value),
                                  )
                                }
                              />
                              <output>
                                {Math.round(value)}
                                {c.unit ?? ""}
                              </output>
                            </div>
                          </Fragment>
                        );
                      })}
                    </section>
                  );
                })}
              </aside>
              <section className="plg-preview-area">
                <div className="plg-preview-panes">
                  <figure>
                    <figcaption>BEFORE</figcaption>
                    {activeId != null && (
                      <img
                        src={original}
                        alt="插件处理前"
                        style={{ transform: `scale(${pluginZoom})` }}
                      />
                    )}
                  </figure>
                  <figure
                    className={
                      pluginMaskPreview ? `mask-preview ${maskShowMode}` : ""
                    }
                  >
                    <figcaption>
                      {pluginMaskPreview ? "MASK" : "AFTER"}
                    </figcaption>
                    {activeId != null && (
                      <img
                        src={preview}
                        alt="插件处理后"
                        style={{ transform: `scale(${pluginZoom})` }}
                      />
                    )}
                  </figure>
                </div>
                <footer className="plg-preview-tools">
                  <button
                    onClick={() =>
                      setPluginZoom((value) =>
                        Math.max(0.25, Number((value - 0.25).toFixed(2))),
                      )
                    }
                    aria-label="插件预览缩小"
                  >
                    −
                  </button>
                  <input
                    type="range"
                    min="0.25"
                    max="4"
                    step="0.25"
                    value={pluginZoom}
                    onChange={(event) =>
                      setPluginZoom(Number(event.target.value))
                    }
                    aria-label="插件预览缩放"
                  />
                  <button
                    onClick={() =>
                      setPluginZoom((value) =>
                        Math.min(4, Number((value + 0.25).toFixed(2))),
                      )
                    }
                    aria-label="插件预览放大"
                  >
                    ＋
                  </button>
                  <span>{Math.round(pluginZoom * 100)}%</span>
                  <button
                    className={pluginMaskPreview ? "on" : ""}
                    onClick={() => setPluginMaskPreview((value) => !value)}
                  >
                    显示蒙版
                  </button>
                </footer>
              </section>
              <aside className="plg-output">
                {(
                  [
                    ["same", "Same Layer"],
                    ["new", "New Layer"],
                    ["mask", "Output Mask"],
                  ] as const
                ).map(([id, label]) => (
                  <button
                    key={id}
                    className={pluginOutput === id ? "on" : ""}
                    onClick={() => setPluginOutput(id)}
                  >
                    <i />
                    {label}
                  </button>
                ))}
              </aside>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}
