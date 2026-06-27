import type { DesktopApi } from "@pixpilot/contracts";

/**
 * 渲染进程统一服务入口：对 preload 暴露的 window.api 的类型化封装。
 *
 * Phase 2 起，各 feature 模块（library/groups/timeline/review/retouch/editor）
 * 经此访问引擎，替代直接散落的 window.api 调用，便于 mock 与测试。
 */
export const api: DesktopApi = window.api;
