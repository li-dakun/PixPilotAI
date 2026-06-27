import { ipcMain } from "electron";
import { IPC } from "@pixpilot/contracts";
import type { SidecarManager } from "../sidecar/manager";
import { postJson } from "./util";

export function register(sidecar: SidecarManager): void {
  ipcMain.handle(
    IPC.photosList,
    (_e, root: string, afterId: number, limit: number, order: string) =>
      sidecar.json(
        `/photos?root=${encodeURIComponent(root)}&after_id=${afterId}&limit=${limit}&order=${order}`,
      ),
  );

  ipcMain.handle(IPC.photoDetail, (_e, id: number) =>
    sidecar.json(`/photo/${id}`),
  );

  ipcMain.handle(IPC.photosRescore, (_e, root: string) =>
    postJson(sidecar, "/rescore", { root }),
  );

  ipcMain.handle(IPC.photosFavorite, (_e, ids: number[], favorite: boolean) =>
    postJson(sidecar, "/photos/favorite", { ids, favorite }),
  );

  ipcMain.handle(
    IPC.photosStatus,
    (_e, root: string, ids: number[], status: string) =>
      postJson(sidecar, "/photos/status", { root, ids, status }),
  );

  ipcMain.handle(IPC.photosDelete, (_e, ids: number[]) =>
    postJson(sidecar, "/photos/delete", { ids }),
  );
}
