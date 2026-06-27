// 渲染层视图相关类型（从 App.tsx 抽出，跨切片复用）。
import type { PhotoStatus } from "@pixpilot/contracts";

export type View =
  | "project"
  | "all"
  | "groups"
  | "timeline"
  | "compare"
  | "retouch"
  | "editor"
  | "presets";
export type CompareMode = "side" | "duel";
export type RetouchModule = "portrait" | "quality" | "background";
export type RetouchRecipe = "natural" | "studio" | "wedding" | "id";
export type RetouchFilter = "all" | "pick" | "fav";
export type SmartCategory =
  | "人像摄影"
  | "风景摄影"
  | "花卉摄影"
  | "街拍摄影"
  | "婚礼摄影"
  | "儿童摄影"
  | "宠物摄影"
  | "建筑摄影"
  | "产品摄影"
  | "美食摄影"
  | "体育摄影";
export type ProblemGroup =
  | "technical"
  | "composition"
  | "aesthetic"
  | "face"
  | "portrait"
  | "landscape"
  | "street"
  | "wedding"
  | "children"
  | "architecture"
  | "product"
  | "food"
  | "sports";
export type Filter =
  | "all"
  | "fav"
  | "pick"
  | "maybe"
  | "reject"
  | `q:${ProblemGroup}`
  | `cat:${SmartCategory}`;
export type SortBy = "total" | "shot" | "like";
export type Counts = Partial<Record<PhotoStatus, number>>;

export interface DuelState {
  champ: number | null;
  challenger: number | null;
  queue: number[];
  eliminated: number[];
  done: boolean;
  winner: number | null;
}

export interface RetouchControlDef {
  key: string;
  label: string;
  value: number;
}
