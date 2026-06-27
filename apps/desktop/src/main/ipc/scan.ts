import fs from "fs";
import { dirname } from "path";
import { ipcMain } from "electron";
import { IPC } from "@pixpilot/contracts";
import type { SidecarManager } from "../sidecar/manager";
import { postJson } from "./util";

export function register(sidecar: SidecarManager): void {
  ipcMain.handle(IPC.scanStart, async (_e, root: string) => {
    let target = root;
    try {
      if (fs.statSync(target).isFile()) target = dirname(target);
    } catch {
      throw new Error(`路径不存在: ${target}`);
    }
    return postJson(sidecar, "/scan", { root: target });
  });

  ipcMain.handle(IPC.scanStatus, (_e, jobId: string) =>
    sidecar.json(`/scan/${jobId}`),
  );
}
