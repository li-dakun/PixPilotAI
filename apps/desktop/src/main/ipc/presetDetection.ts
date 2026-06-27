import { basename, extname } from "node:path";
import type {
  ImportedPresetDto,
  PresetBrand,
  PresetFormat,
} from "@pixpilot/contracts";

export const FORMAT_BY_EXTENSION: Record<string, PresetFormat> = {
  ".ncp": "ncp",
  ".np2": "np2",
  ".np3": "np3",
  ".pf2": "pf2",
  ".pf3": "pf3",
  ".cff": "cff",
  ".cube": "cube",
  ".3dl": "3dl",
  ".lut": "lut",
  ".look": "look",
  ".csp": "csp",
};

export const PRESET_EXTENSIONS = new Set(Object.keys(FORMAT_BY_EXTENSION));

export interface PresetDetection {
  brand: PresetBrand;
  format: PresetFormat;
  detectedBy: ImportedPresetDto["detected_by"];
}

export function detectPreset(
  sourceName: string,
  bytes: Buffer,
): PresetDetection | null {
  const extension = extname(sourceName).toLowerCase();
  const format = FORMAT_BY_EXTENSION[extension];
  if (!format) return null;
  if ([".ncp", ".np2", ".np3"].includes(extension))
    return { brand: "尼康", format, detectedBy: "extension" };
  if ([".pf2", ".pf3", ".cff"].includes(extension))
    return { brand: "佳能", format, detectedBy: "extension" };

  const pathHint = sourceName.toLowerCase();
  const baseHint = basename(sourceName).toLowerCase();
  const contentHint = bytes
    .subarray(0, Math.min(bytes.length, 512 * 1024))
    .toString("latin1")
    .toLowerCase();
  const hints = `${pathHint}\n${contentHint}`;
  const has = (terms: string[]): boolean =>
    terms.some((term) => hints.includes(term));
  const sourceDetection = (
    terms: string[],
  ): ImportedPresetDto["detected_by"] =>
    terms.some((term) => baseHint.includes(term))
      ? "filename"
      : terms.some((term) => pathHint.includes(term))
        ? "folder"
        : "content";

  const brandRules: Array<{
    brand: PresetBrand;
    terms: string[];
    sourceTerms: string[];
  }> = [
    {
      brand: "尼康",
      terms: ["nikon", "picture control", "n-log"],
      sourceTerms: ["nikon", "n-log"],
    },
    {
      brand: "佳能",
      terms: ["canon", "picture style", "c-log", "cinema gamut"],
      sourceTerms: ["canon", "c-log"],
    },
    {
      brand: "富士",
      terms: [
        "fujifilm",
        "fuji ",
        "provia",
        "velvia",
        "astia",
        "classic chrome",
        "classic neg",
        "eterna",
        "acros",
        "reala ace",
        "nostalgic neg",
        "pro neg",
      ],
      sourceTerms: ["fujifilm", "fuji", "provia", "velvia", "eterna", "acros"],
    },
    {
      brand: "索尼",
      terms: [
        "sony",
        "s-cinetone",
        "s-log",
        "slog",
        "venice",
        "cine ei",
        "alpha ",
        "fx3",
        "fx6",
        "fx9",
      ],
      sourceTerms: ["sony", "s-cinetone", "s-log", "slog", "venice"],
    },
  ];
  for (const rule of brandRules) {
    if (has(rule.terms))
      return {
        brand: rule.brand,
        format,
        detectedBy: sourceDetection(rule.sourceTerms),
      };
  }
  return { brand: "未分类", format, detectedBy: "unknown" };
}
