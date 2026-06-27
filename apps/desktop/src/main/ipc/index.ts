import type { SidecarManager } from "../sidecar/manager";
import * as albums from "./albums";
import * as edit from "./edit";
import * as groups from "./groups";
import * as models from "./models";
import * as photos from "./photos";
import * as plugins from "./plugins";
import * as preference from "./preference";
import * as presets from "./presets";
import * as scan from "./scan";
import * as system from "./system";

const MODULES = [
  system,
  scan,
  photos,
  groups,
  albums,
  models,
  edit,
  preference,
  plugins,
  presets,
];

/** 注册所有按域拆分的 IPC handler。 */
export function registerIpc(sidecar: SidecarManager): void {
  for (const m of MODULES) m.register(sidecar);
}
