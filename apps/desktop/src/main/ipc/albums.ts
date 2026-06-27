import { ipcMain } from "electron";
import { IPC } from "@pixpilot/contracts";
import type { SidecarManager } from "../sidecar/manager";
import { postJson } from "./util";

export function register(sidecar: SidecarManager): void {
  ipcMain.handle(IPC.albumsList, () => sidecar.json("/albums"));

  ipcMain.handle(IPC.albumsDelete, (_e, albumId: number) =>
    sidecar.json(`/albums/${albumId}`, { method: "DELETE" }),
  );

  ipcMain.handle(IPC.categoriesRebuild, (_e, root: string) =>
    postJson(sidecar, "/categories/rebuild", { root }),
  );
}
