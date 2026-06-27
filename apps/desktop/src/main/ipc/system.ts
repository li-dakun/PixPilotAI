import { BrowserWindow, dialog, ipcMain, Menu, shell } from "electron";
import { IPC } from "@pixpilot/contracts";
import type { SidecarManager } from "../sidecar/manager";

export function register(sidecar: SidecarManager): void {
  ipcMain.handle(IPC.sidecarInfo, () => sidecar.info());

  ipcMain.handle(IPC.pickFolder, async () => {
    const r = await dialog.showOpenDialog({
      title: "选择照片文件夹",
      properties: ["openDirectory"],
    });
    return r.canceled ? null : r.filePaths[0];
  });

  // 主内容区右键：弹出原生菜单，「在文件夹中显示」打开该图片所在目录并选中文件。
  ipcMain.handle(IPC.photoContextMenu, (event, path: string) => {
    if (!path) return;
    const menu = Menu.buildFromTemplate([
      {
        label:
          process.platform === "darwin" ? "在访达中显示" : "在文件夹中显示",
        click: () => shell.showItemInFolder(path),
      },
    ]);
    const win = BrowserWindow.fromWebContents(event.sender) ?? undefined;
    menu.popup({ window: win });
  });
}
