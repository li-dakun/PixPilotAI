import { app, BrowserWindow } from "electron";
import { pinUserDataForContinuity } from "./core/paths";
import { createWindow, setDockIcon } from "./core/window";
import { registerIpc } from "./ipc";
import { SidecarManager } from "./sidecar/manager";

const sidecar = new SidecarManager();
let shuttingDown = false;

// 早于 whenReady：固定本地库目录（改名不丢数据）
pinUserDataForContinuity();

const gotSingleInstanceLock = app.requestSingleInstanceLock();
if (!gotSingleInstanceLock) {
  app.quit();
} else {
  app.on("second-instance", () => {
    const win = BrowserWindow.getAllWindows()[0];
    if (!win) return;
    if (win.isMinimized()) win.restore();
    win.focus();
  });

  app.whenReady().then(() => {
    registerIpc(sidecar);
    setDockIcon();
    createWindow();

    sidecar.start().catch((err) => {
      console.error("[engine] 启动失败:", err);
    });

    app.on("activate", () => {
      if (BrowserWindow.getAllWindows().length === 0) createWindow();
    });
  });
}

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", () => {
  shuttingDown = true;
  sidecar.stopAll();
});

// 进程被信号终止时也尽量收尾（能收到信号的路径）；收不到信号的强杀场景由引擎自带的
// 父进程看门狗兜底。
for (const sig of ["SIGINT", "SIGTERM", "SIGHUP"] as const) {
  process.on(sig, () => {
    if (shuttingDown) return;
    shuttingDown = true;
    sidecar.stopAll();
    process.exit(0);
  });
}

process.on("exit", () => {
  if (shuttingDown) return;
  shuttingDown = true;
  sidecar.stopAll();
});
