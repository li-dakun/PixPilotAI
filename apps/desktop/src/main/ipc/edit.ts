import { ipcMain } from "electron";
import { IPC } from "@pixpilot/contracts";
import type { SidecarManager } from "../sidecar/manager";
import { postJson } from "./util";

export function register(sidecar: SidecarManager): void {
  ipcMain.handle(IPC.photosExport, (_e, ids: number[], label: string) =>
    postJson(sidecar, "/export", { ids, label }),
  );

  ipcMain.handle(IPC.photoRetouch, (_e, payload: unknown) =>
    postJson(sidecar, "/retouch", payload),
  );

  ipcMain.handle(IPC.editorRender, (_e, payload: unknown) =>
    postJson(sidecar, "/editor/render", payload),
  );

  ipcMain.handle(IPC.photosReweight, (_e, opts: unknown) =>
    postJson(sidecar, "/reweight", opts),
  );

  ipcMain.handle(IPC.scoringRulesGet, () => sidecar.json("/scoring/rules"));

  ipcMain.handle(
    IPC.scoringRulesSave,
    (_e, root: string, rules: Record<string, Record<string, number>>) =>
      postJson(sidecar, "/scoring/rules", { root, rules }),
  );
}
