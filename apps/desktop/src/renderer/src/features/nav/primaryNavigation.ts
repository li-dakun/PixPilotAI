import type { View } from "../../shared/viewTypes";

export type PrimaryNavigation = "albums" | "selection" | "editor" | "presets";

export function primaryNavigationForView(view: View): PrimaryNavigation {
  if (view === "editor") return "editor";
  if (view === "presets") return "presets";
  if (view === "project") return "albums";
  return "selection";
}
