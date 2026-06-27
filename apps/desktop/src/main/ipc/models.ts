import { ipcMain } from "electron";
import { IPC } from "@pixpilot/contracts";
import type { SidecarManager } from "../sidecar/manager";
import { postJson } from "./util";

export function register(sidecar: SidecarManager): void {
  ipcMain.handle(IPC.modelsStatus, () => sidecar.json("/models/status"));

  ipcMain.handle(IPC.modelsDeep, (_e, enabled: boolean) =>
    postJson(sidecar, "/models/deep", { enabled }),
  );

  ipcMain.handle(IPC.modelsPacks, () => sidecar.json("/models/packs"));

  ipcMain.handle(IPC.modelsDownloadPack, (_e, pack: string) =>
    postJson(sidecar, "/models/packs/download", { pack }),
  );

  ipcMain.handle(IPC.modelsSelectPack, (_e, pack: string) =>
    postJson(sidecar, "/models/packs/select", { pack }),
  );

  ipcMain.handle(IPC.modelsConfig, () => sidecar.json("/models/config"));

  ipcMain.handle(IPC.modelsSaveConfig, (_e, weights: Record<string, number>) =>
    postJson(sidecar, "/models/config", { weights }),
  );
}
