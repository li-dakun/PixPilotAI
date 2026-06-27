// 渲染进程全局：window.api 由 preload 经 contextBridge 注入，形状来自共享契约。
import type { DesktopApi } from "@pixpilot/contracts";

declare global {
  interface Window {
    api: DesktopApi;
  }
}

export {};
