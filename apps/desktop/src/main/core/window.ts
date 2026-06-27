import { app, BrowserWindow, nativeImage } from "electron";
import { join } from "path";

export function iconPath(name: string): string {
  return join(app.getAppPath(), "assets", name);
}

export function createWindow(): BrowserWindow {
  const win = new BrowserWindow({
    width: 1280,
    height: 820,
    minWidth: 980,
    minHeight: 620,
    title: "像素领航员", // UI 显示品牌保持不变
    titleBarStyle: "hiddenInset",
    trafficLightPosition: { x: 12, y: 12 },
    icon: iconPath("icon.png"),
    backgroundColor: "#141417",
    webPreferences: {
      preload: join(__dirname, "../preload/index.js"),
    },
  });

  if (process.env.ELECTRON_RENDERER_URL) {
    win.loadURL(process.env.ELECTRON_RENDERER_URL);
  } else {
    win.loadFile(join(__dirname, "../renderer/index.html"));
  }
  return win;
}

export function setDockIcon(): void {
  if (process.platform === "darwin") {
    const dockIcon = nativeImage.createFromPath(iconPath("icon.png"));
    if (!dockIcon.isEmpty()) app.dock?.setIcon(dockIcon);
  }
}
