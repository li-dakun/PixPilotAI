import { ipcMain } from "electron";
import { IPC } from "@pixpilot/contracts";
import type { SidecarManager } from "../sidecar/manager";
import { postJson } from "./util";

export function register(sidecar: SidecarManager): void {
  ipcMain.handle(IPC.preferenceTrain, (_e, root: string) =>
    postJson(sidecar, "/preference/train", { root }),
  );
}
