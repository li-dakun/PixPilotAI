import { ipcMain } from "electron";
import { IPC } from "@pixpilot/contracts";
import type { SidecarManager } from "../sidecar/manager";
import { postJson } from "./util";

export function register(sidecar: SidecarManager): void {
  ipcMain.handle(
    IPC.clusterRun,
    (_e, root: string, opts: { window_seconds?: number; threshold?: number }) =>
      postJson(sidecar, "/cluster", { root, ...opts }),
  );

  ipcMain.handle(IPC.groupsList, (_e, root: string) =>
    sidecar.json(`/groups?root=${encodeURIComponent(root)}`),
  );

  ipcMain.handle(IPC.timelineList, (_e, root: string, gapMinutes: number) =>
    sidecar.json(
      `/timeline?root=${encodeURIComponent(root)}&gap_minutes=${gapMinutes}`,
    ),
  );
}
