import { app } from "electron";
import { join } from "path";
import fs from "fs";

// 改名 PhotoMindAI → PixPilotAI 后，沿用既有 userData 目录，避免已扫描的本地库与已下载模型丢失。
// 仅当历史目录存在时固定指向它；全新安装则使用 PixPilotAI 默认目录。
const LEGACY_USERDATA_NAME = "PhotoMind AI";

export function pinUserDataForContinuity(): void {
  try {
    const legacy = join(app.getPath("appData"), LEGACY_USERDATA_NAME);
    if (fs.existsSync(join(legacy, "data"))) {
      app.setPath("userData", legacy);
      console.log(`[paths] 沿用既有本地库目录: ${legacy}`);
    }
  } catch (err) {
    console.error("[paths] 固定 userData 失败:", err);
  }
}
