// 照片筛选/统计/解读工具（从 App.tsx 抽出）。
import type { PhotoDetailDto, PhotoDto } from "@pixpilot/contracts";
import type { Counts, Filter, ProblemGroup } from "./viewTypes";

export function hasProblem(p: PhotoDto, types: string[]): boolean {
  return p.problem_types?.some((t) => types.includes(t)) ?? false;
}

export function hasProblemGroup(p: PhotoDto, group: ProblemGroup): boolean {
  return p.problem_groups?.includes(group) ?? false;
}

// 问题照片优先读取后端 V6.0 problems；旧库未重析时回退到基础分阈值。
export function photoMatches(p: PhotoDto, key: Filter): boolean {
  if (key.startsWith("cat:")) return p.category === key.slice(4);
  if (key.startsWith("q:")) {
    const group = key.slice(2) as ProblemGroup;
    if (hasProblemGroup(p, group)) return true;
    if (group === "technical") {
      return (
        hasProblem(p, [
          "focus",
          "overexposure",
          "underexposure",
          "noise",
          "white_balance",
          "color",
        ]) ||
        (p.sharpness != null && p.sharpness < 35) ||
        (p.exposure != null && p.exposure < 50)
      );
    }
    if (group === "composition") {
      return (
        hasProblem(p, [
          "subject_small",
          "imbalance",
          "composition",
          "edge_crop",
          "missing_foreground",
        ]) ||
        (p.composition != null && p.composition < 60)
      );
    }
    if (group === "aesthetic") return p.aesthetic != null && p.aesthetic < 58;
    return false;
  }
  switch (key) {
    case "pick":
      return p.status === "pick";
    case "maybe":
      return p.status === "maybe";
    case "fav":
      return Boolean(p.favorite);
    case "reject":
      return p.status === "reject";
    default:
      return true;
  }
}

export function countStatuses(list: PhotoDto[]): Counts {
  return list.reduce<Counts>((acc, p) => {
    acc[p.status] = (acc[p.status] ?? 0) + 1;
    return acc;
  }, {});
}

export function aiSummary(d: PhotoDetailDto, isRep: boolean): string {
  const parts: string[] = [];
  const pipe = d.scores?.pipeline;
  if (pipe) {
    parts.push(
      `场景识别为${pipe.scene_category || d.category || "未识别"}，进入${d.category || pipe.scene_category || "通用"}评分模板`,
    );
    parts.push(
      `构图 ${Math.round(pipe.composition_score)}、审美 ${Math.round(pipe.aesthetic_score)}、情绪 ${Math.round(pipe.emotion_score)}、叙事 ${Math.round(pipe.narrative_score)}`,
    );
    parts.push(
      `综合评分 ${Math.round(pipe.total_score)}，${pipe.auto_pick ? "达到自动精选候选" : "未达到自动精选阈值"}`,
    );
  } else if (d.total != null) {
    parts.push(`综合质量 ${Math.round(d.total)} 分`);
  }
  if (d.sharpness != null && d.exposure != null)
    parts.push(
      `清晰度 ${Math.round(d.sharpness)}、曝光 ${Math.round(d.exposure)}`,
    );
  if (d.status === "reject") {
    if ((d.sharpness ?? 100) < 20) parts.push("清晰度偏低，判为糊片");
    else if ((d.exposure ?? 100) < 40) parts.push("存在明显过曝或欠曝");
  }
  if (d.scores?.problems?.length) {
    parts.push(
      `检测到 ${d.scores.problems.length} 项问题：${d.scores.problems
        .slice(0, 3)
        .map((p) => p.label)
        .join("、")}`,
    );
  }
  if (isRep) parts.push("为相似组内综合质量最高，已推荐为代表");
  return parts.length ? parts.join("；") + "。" : "该照片暂无评分数据。";
}
