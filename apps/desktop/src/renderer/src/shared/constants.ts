// 渲染层视图常量（从 App.tsx 抽出）。
import type { PhotoStatus } from "@pixpilot/contracts";
import type {
  ProblemGroup,
  RetouchControlDef,
  RetouchModule,
  RetouchRecipe,
  SmartCategory,
} from "./viewTypes";

export const RETOUCH_RECIPES: Array<{
  id: RetouchRecipe;
  icon: string;
  name: string;
  desc: string;
  fit: string;
}> = [
  {
    id: "natural",
    icon: "✦",
    name: "自然人像",
    desc: "清透肤色、轻磨皮、眼神增强",
    fit: "94%",
  },
  {
    id: "studio",
    icon: "◈",
    name: "商业精修",
    desc: "质感皮肤、立体光影、高清锐化",
    fit: "88%",
  },
  {
    id: "wedding",
    icon: "◇",
    name: "婚礼统一",
    desc: "白纱保护、肤色统一、批量风格",
    fit: "91%",
  },
  {
    id: "id",
    icon: "▣",
    name: "证件照",
    desc: "换背景、头肩比例、规格导出",
    fit: "72%",
  },
];

export const RETOUCH_CONTROLS: Record<RetouchModule, RetouchControlDef[]> = {
  portrait: [
    { key: "skin", label: "磨皮", value: 42 },
    { key: "blemish", label: "祛痘", value: 58 },
    { key: "tone", label: "肤色统一", value: 64 },
    { key: "eyes", label: "眼神增强", value: 24 },
    { key: "teeth", label: "牙齿提亮", value: 12 },
  ],
  quality: [
    { key: "clarity", label: "变清晰", value: 47 },
    { key: "denoise", label: "降噪", value: 31 },
    { key: "deblur", label: "去模糊", value: 18 },
    { key: "highlight", label: "高光修复", value: 36 },
    { key: "detail", label: "细节增强", value: 28 },
  ],
  background: [
    { key: "blur", label: "背景虚化", value: 18 },
    { key: "remove", label: "清理杂物", value: 35 },
    { key: "edge", label: "主体边缘", value: 44 },
    { key: "clean", label: "背景纯化", value: 20 },
    { key: "expand", label: "扩图补边", value: 0 },
  ],
};

export const RETOUCH_INITIAL_VALUES: Record<string, number> = Object.values(
  RETOUCH_CONTROLS,
)
  .flat()
  .reduce<Record<string, number>>((acc, item) => {
    acc[item.key] = item.value;
    return acc;
  }, {});

export const SMART_CATEGORIES: SmartCategory[] = [
  "人像摄影",
  "风景摄影",
  "花卉摄影",
  "街拍摄影",
  "婚礼摄影",
  "儿童摄影",
  "宠物摄影",
  "建筑摄影",
  "产品摄影",
  "美食摄影",
  "体育摄影",
];

export const CATEGORY_COLOR: Record<SmartCategory, string> = {
  人像摄影: "#e0738f",
  风景摄影: "#6ec08a",
  花卉摄影: "#e86aa8",
  街拍摄影: "#d8b45a",
  婚礼摄影: "#e08a9a",
  儿童摄影: "#f0b86e",
  宠物摄影: "#b58a5a",
  建筑摄影: "#6e9ac0",
  产品摄影: "#9b8def",
  美食摄影: "#d47a58",
  体育摄影: "#6ec0b0",
};

export const PROBLEM_GROUPS: Array<{
  key: ProblemGroup;
  label: string;
  color: string;
}> = [
  { key: "technical", label: "技术问题", color: "#c98a6a" },
  { key: "face", label: "闭眼 / 人脸问题", color: "#e0738f" },
  { key: "composition", label: "构图问题", color: "#9b8def" },
  { key: "aesthetic", label: "审美问题", color: "#6e9ac0" },
  { key: "portrait", label: "人像问题", color: "#e0738f" },
  { key: "landscape", label: "风景问题", color: "#6ec08a" },
  { key: "street", label: "街拍问题", color: "#d8b45a" },
  { key: "wedding", label: "婚礼问题", color: "#e08a9a" },
  { key: "children", label: "儿童问题", color: "#f0b86e" },
  { key: "architecture", label: "建筑问题", color: "#6e9ac0" },
  { key: "product", label: "产品问题", color: "#9b8def" },
  { key: "food", label: "美食问题", color: "#d47a58" },
  { key: "sports", label: "体育问题", color: "#6ec0b0" },
];

export const STATUS_LABEL: Record<PhotoStatus, string> = {
  none: "未分类",
  pick: "精选",
  maybe: "待定",
  reject: "淘汰",
};

export const railLogoUrl = new URL("../assets/Image2.png", import.meta.url)
  .href;
export const MAX_IMPORT_PHOTOS = 50000;
export const SCAN_REFRESH_BATCH = 2000;
