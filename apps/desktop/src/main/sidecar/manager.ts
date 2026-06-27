import { spawn, ChildProcess, execFileSync } from "child_process";
import { app } from "electron";
import { join, resolve } from "path";
import fs from "fs";
import net from "net";
import { Agent } from "undici";

// 本地引擎的部分操作是同步长任务（如 /categories/rebuild、/rescore、/reweight、/cluster、
// /preference/train），对整库逐张跑 CLIP 推理可能耗时数分钟。undici 默认 5 分钟 headers 超时
// 会把这类请求判为 fetch failed。由于全部是对本机自有引擎的 localhost 调用，这里关闭 headers/body
// 超时（仅保留连接超时），避免长任务被误杀。
const ENGINE_DISPATCHER = new Agent({
  headersTimeout: 0,
  bodyTimeout: 0,
  connectTimeout: 10_000,
});
const SIDECAR_EXIT_GRACE_MS = 800;

export interface SidecarInfo {
  port: number;
  ready: boolean;
  caps: Record<string, unknown>;
}

interface SidecarProcessInfo {
  pid: number;
  ppid: number;
  command: string;
}

function freePort(): Promise<number> {
  return new Promise((resolvePort, reject) => {
    const srv = net.createServer();
    srv.once("error", reject);
    srv.listen(0, "127.0.0.1", () => {
      const addr = srv.address();
      const port = typeof addr === "object" && addr ? addr.port : 0;
      srv.close(() => resolvePort(port));
    });
  });
}

/** 引擎目录（Python 包 pixpilot_engine 所在）。dev 下位于 monorepo 的 engine/。 */
export function engineDir(): string {
  if (process.env.PIXPILOT_ENGINE_DIR) return process.env.PIXPILOT_ENGINE_DIR;
  // app.getAppPath() 在 dev 下为 apps/desktop，引擎在 ../../engine
  return resolve(app.getAppPath(), "..", "..", "engine");
}

function resolvePython(dir: string): string {
  if (process.env.SIDECAR_PYTHON) return process.env.SIDECAR_PYTHON;
  const venv =
    process.platform === "win32"
      ? join(dir, ".venv", "Scripts", "python.exe")
      : join(dir, ".venv", "bin", "python");
  if (fs.existsSync(venv)) return venv;
  return process.platform === "win32" ? "python" : "python3";
}

function sleepSync(ms: number): void {
  const shared = new SharedArrayBuffer(4);
  const arr = new Int32Array(shared);
  Atomics.wait(arr, 0, 0, ms);
}

function pidAlive(pid: number): boolean {
  try {
    process.kill(pid, 0);
    return true;
  } catch {
    return false;
  }
}

function signalPid(pid: number, signal: NodeJS.Signals): void {
  try {
    process.kill(pid, signal);
  } catch {
    /* 进程可能已经退出 */
  }
}

function normalizeForMatch(value: string): string {
  return value.replace(/\\/g, "/");
}

function listSidecarProcesses(dataDir: string, excludePids = new Set<number>()): SidecarProcessInfo[] {
  if (process.platform === "win32") return [];
  let output = "";
  try {
    output = execFileSync("ps", ["-axo", "pid=,ppid=,command="], {
      encoding: "utf8",
      stdio: ["ignore", "pipe", "ignore"],
    });
  } catch {
    return [];
  }
  const normalizedDataDir = normalizeForMatch(dataDir);
  const currentPid = process.pid;
  const rows: SidecarProcessInfo[] = [];
  for (const line of output.split(/\r?\n/)) {
    const match = line.match(/^\s*(\d+)\s+(\d+)\s+(.+)$/);
    if (!match) continue;
    const pid = Number(match[1]);
    const ppid = Number(match[2]);
    const command = match[3] ?? "";
    if (!Number.isFinite(pid) || pid <= 0 || pid === currentPid || excludePids.has(pid)) continue;
    const normalizedCommand = normalizeForMatch(command);
    const isEngine = normalizedCommand.includes("pixpilot_engine") || normalizedCommand.includes("pixpilot-engine");
    if (!isEngine) continue;
    if (!normalizedCommand.includes("--data-dir")) continue;
    if (!normalizedCommand.includes(normalizedDataDir)) continue;
    rows.push({ pid, ppid, command });
  }
  return rows;
}

function terminatePids(pids: number[], forceAfterMs = SIDECAR_EXIT_GRACE_MS): void {
  const unique = Array.from(new Set(pids)).filter((pid) => pid > 0);
  if (unique.length === 0) return;
  for (const pid of unique) signalPid(pid, "SIGTERM");
  const deadline = Date.now() + forceAfterMs;
  while (Date.now() < deadline) {
    if (unique.every((pid) => !pidAlive(pid))) return;
    sleepSync(50);
  }
  for (const pid of unique) {
    if (pidAlive(pid)) signalPid(pid, "SIGKILL");
  }
}

/** 打包后随安装包分发的、PyInstaller 冻结的独立引擎可执行文件路径（存在才用）。 */
function frozenEngineBin(): string | null {
  const name =
    process.platform === "win32" ? "pixpilot-engine.exe" : "pixpilot-engine";
  // electron-builder extraResources 把 engine/dist/pixpilot-engine 投放到 resourcesPath/engine
  const bin = join(process.resourcesPath, "engine", name);
  return fs.existsSync(bin) ? bin : null;
}

/** 本地引擎进程生命周期：选空闲端口 → spawn → /health 就绪探测 → 退出清理。 */
export class SidecarManager {
  private proc: ChildProcess | null = null;
  private port = 0;
  private ready = false;
  private caps: Record<string, unknown> = {};

  info(): SidecarInfo {
    return { port: this.port, ready: this.ready, caps: this.caps };
  }

  async start(): Promise<void> {
    const dir = engineDir();
    const python = resolvePython(dir);
    const dataDir = join(app.getPath("userData"), "data");
    fs.mkdirSync(dataDir, { recursive: true });
    // 开发热重启 / 崩溃恢复 / 二次启动前，先清掉同一个本地库目录下遗留的旧引擎。
    // 只匹配 pixpilot_engine + 当前 data-dir，避免误伤其它 Python/用户进程。
    const stale = listSidecarProcesses(dataDir);
    if (stale.length > 0) {
      console.warn(`[engine] 清理遗留引擎进程: ${stale.map((p) => p.pid).join(", ")}`);
      terminatePids(stale.map((p) => p.pid));
    }
    this.port = await freePort();

    // 引擎参数（dev 与打包共用）。打包内置模型目录（只读，用户数据缺模型时回退）：
    // dev 用项目 resources/models，打包后用 resourcesPath/models（electron-builder extraResources 投放）。
    const bundledModels = app.isPackaged
      ? join(process.resourcesPath, "models")
      : join(app.getAppPath(), "resources", "models");
    const engineArgs = ["--port", String(this.port), "--data-dir", dataDir];
    if (fs.existsSync(bundledModels)) {
      engineArgs.push("--bundled-models", bundledModels);
    }
    // 引擎自带「父进程看门狗」：主进程一旦消失（含 dev 热重启/崩溃被强杀，来不及发
    // 清理信号的场景）就自动退出，避免堆积成吃内存的孤儿进程。
    engineArgs.push("--parent-pid", String(process.pid));

    // 打包后优先用 PyInstaller 冻结的独立引擎二进制（无需用户机器装 Python）；
    // 否则走 dev 路径：用 monorepo 的 .venv 跑 `python -m pixpilot_engine`。
    const frozen = app.isPackaged ? frozenEngineBin() : null;
    let cmd: string;
    let args: string[];
    let cwd: string;
    if (frozen) {
      cmd = frozen;
      args = engineArgs;
      cwd = join(process.resourcesPath, "engine");
    } else {
      cmd = python;
      args = ["-m", "pixpilot_engine", ...engineArgs];
      cwd = dir;
    }
    console.log(`[engine] 启动: ${cmd} ${args.join(" ")} (cwd=${cwd})`);
    this.proc = spawn(cmd, args, {
      cwd,
      stdio: ["ignore", "pipe", "pipe"],
    });
    this.proc.stdout?.on("data", (d: Buffer) =>
      console.log(`[engine] ${String(d).trimEnd()}`),
    );
    this.proc.stderr?.on("data", (d: Buffer) =>
      console.error(`[engine] ${String(d).trimEnd()}`),
    );
    this.proc.on("exit", (code) => {
      this.ready = false;
      console.log(`[engine] 进程退出 code=${code}`);
    });

    await this.waitHealthy(20000);
    console.log(`[engine] 就绪 http://127.0.0.1:${this.port}`);
  }

  private async waitHealthy(timeoutMs: number): Promise<void> {
    const t0 = Date.now();
    while (Date.now() - t0 < timeoutMs) {
      if (this.proc && this.proc.exitCode !== null) {
        throw new Error(
          "引擎进程异常退出。请先运行 npm run setup:py 安装 Python 依赖",
        );
      }
      try {
        const res = await fetch(`http://127.0.0.1:${this.port}/health`);
        if (res.ok) {
          this.caps = (await res.json()) as Record<string, unknown>;
          this.ready = true;
          return;
        }
      } catch {
        await new Promise((r) => setTimeout(r, 250));
      }
    }
    throw new Error("引擎健康检查超时（20s）");
  }

  async json<T = unknown>(path: string, init?: RequestInit): Promise<T> {
    if (!this.ready) throw new Error("本地 AI 引擎尚未就绪，请稍候");
    const res = await fetch(`http://127.0.0.1:${this.port}${path}`, {
      ...init,
      dispatcher: ENGINE_DISPATCHER,
    } as RequestInit & { dispatcher: Agent });
    if (!res.ok) {
      const text = await res.text();
      throw new Error(`引擎请求失败 ${path} (${res.status}): ${text}`);
    }
    return (await res.json()) as T;
  }

  stop(): void {
    const proc = this.proc;
    this.proc = null;
    this.ready = false;
    if (!proc || proc.exitCode !== null) return;
    const pid = proc.pid;
    try {
      proc.kill("SIGTERM");
    } catch {
      /* 进程可能已退出 */
    }
    // SIGTERM 后若引擎没在 3s 内退出（如卡在长任务里），强制 SIGKILL 兜底，绝不残留。
    const killer = setTimeout(() => {
      try {
        if (pid && proc.exitCode === null) process.kill(pid, "SIGKILL");
      } catch {
        /* 已退出 */
      }
    }, 3000);
    killer.unref?.();
  }

  stopAll(): void {
    const dataDir = join(app.getPath("userData"), "data");
    const pids: number[] = [];
    const proc = this.proc;
    this.proc = null;
    this.ready = false;
    if (proc?.pid && proc.exitCode === null) pids.push(proc.pid);
    pids.push(...listSidecarProcesses(dataDir, new Set(pids)).map((p) => p.pid));
    terminatePids(pids);
  }
}
