import { spawn, ChildProcess } from 'child_process'
import { app } from 'electron'
import { join, resolve } from 'path'
import fs from 'fs'
import net from 'net'

export interface SidecarInfo {
  port: number
  ready: boolean
  caps: Record<string, unknown>
}

function freePort(): Promise<number> {
  return new Promise((resolvePort, reject) => {
    const srv = net.createServer()
    srv.once('error', reject)
    srv.listen(0, '127.0.0.1', () => {
      const addr = srv.address()
      const port = typeof addr === 'object' && addr ? addr.port : 0
      srv.close(() => resolvePort(port))
    })
  })
}

/** 引擎目录（Python 包 pixpilot_engine 所在）。dev 下位于 monorepo 的 engine/。 */
export function engineDir(): string {
  if (process.env.PIXPILOT_ENGINE_DIR) return process.env.PIXPILOT_ENGINE_DIR
  // app.getAppPath() 在 dev 下为 apps/desktop，引擎在 ../../engine
  return resolve(app.getAppPath(), '..', '..', 'engine')
}

function resolvePython(dir: string): string {
  if (process.env.SIDECAR_PYTHON) return process.env.SIDECAR_PYTHON
  const venv =
    process.platform === 'win32'
      ? join(dir, '.venv', 'Scripts', 'python.exe')
      : join(dir, '.venv', 'bin', 'python')
  if (fs.existsSync(venv)) return venv
  return process.platform === 'win32' ? 'python' : 'python3'
}

/** 本地引擎进程生命周期：选空闲端口 → spawn → /health 就绪探测 → 退出清理。 */
export class SidecarManager {
  private proc: ChildProcess | null = null
  private port = 0
  private ready = false
  private caps: Record<string, unknown> = {}

  info(): SidecarInfo {
    return { port: this.port, ready: this.ready, caps: this.caps }
  }

  async start(): Promise<void> {
    this.port = await freePort()
    const dir = engineDir()
    const python = resolvePython(dir)
    const dataDir = join(app.getPath('userData'), 'data')
    fs.mkdirSync(dataDir, { recursive: true })

    const args = ['-m', 'pixpilot_engine', '--port', String(this.port), '--data-dir', dataDir]
    console.log(`[engine] 启动: ${python} ${args.join(' ')} (cwd=${dir})`)
    this.proc = spawn(python, args, { cwd: dir, stdio: ['ignore', 'pipe', 'pipe'] })
    this.proc.stdout?.on('data', (d: Buffer) => console.log(`[engine] ${String(d).trimEnd()}`))
    this.proc.stderr?.on('data', (d: Buffer) => console.error(`[engine] ${String(d).trimEnd()}`))
    this.proc.on('exit', (code) => {
      this.ready = false
      console.log(`[engine] 进程退出 code=${code}`)
    })

    await this.waitHealthy(20000)
    console.log(`[engine] 就绪 http://127.0.0.1:${this.port}`)
  }

  private async waitHealthy(timeoutMs: number): Promise<void> {
    const t0 = Date.now()
    while (Date.now() - t0 < timeoutMs) {
      if (this.proc && this.proc.exitCode !== null) {
        throw new Error('引擎进程异常退出。请先运行 npm run setup:py 安装 Python 依赖')
      }
      try {
        const res = await fetch(`http://127.0.0.1:${this.port}/health`)
        if (res.ok) {
          this.caps = (await res.json()) as Record<string, unknown>
          this.ready = true
          return
        }
      } catch {
        await new Promise((r) => setTimeout(r, 250))
      }
    }
    throw new Error('引擎健康检查超时（20s）')
  }

  async json<T = unknown>(path: string, init?: RequestInit): Promise<T> {
    if (!this.ready) throw new Error('本地 AI 引擎尚未就绪，请稍候')
    const res = await fetch(`http://127.0.0.1:${this.port}${path}`, init)
    if (!res.ok) {
      const text = await res.text()
      throw new Error(`引擎请求失败 ${path} (${res.status}): ${text}`)
    }
    return (await res.json()) as T
  }

  stop(): void {
    if (!this.proc) return
    try {
      this.proc.kill()
    } catch {
      /* 进程可能已退出 */
    }
    this.proc = null
    this.ready = false
  }
}
