import { app, dialog, ipcMain, nativeImage } from 'electron'
import { randomUUID } from 'node:crypto'
import { basename, extname, join, parse } from 'node:path'
import { access, cp, mkdir, readFile, readdir, rm, writeFile } from 'node:fs/promises'
import { execFile, spawn } from 'node:child_process'
import { promisify } from 'node:util'
import AdmZip from 'adm-zip'
import {
  IPC,
  type ImportedPluginDto,
  type PluginAdapter,
  type PluginImportResult,
  type PluginLaunchRequest,
  type PluginLaunchResult,
  type RetouchPluginSchema,
  type RetouchPluginKind
} from '@pixpilot/contracts'
import type { SidecarManager } from '../sidecar/manager'

function pluginRoot(): string {
  return join(app.getPath('userData'), 'plugins')
}

function manifestPath(): string {
  return join(pluginRoot(), 'manifest.json')
}

const execFileAsync = promisify(execFile)

const ALLOWED_EXTENSIONS = new Set([
  '.app', '.plugin', '.bundle', '.8bf', '.aip', '.dylib', '.so', '.dll', '.zip', '.json',
  '.pixplugin',
  // 安装包形态（如 Imagenomic Portraiture Installer）：macOS .pkg/.mpkg/.dmg、Windows .exe/.msi。
  '.pkg', '.mpkg', '.dmg', '.exe', '.msi'
])

/** 转义注入到 ExtendScript 字符串字面量中的路径（反斜杠与双引号）。 */
function escapeForJsx(path: string): string {
  return path.replace(/\\/g, '\\\\').replace(/"/g, '\\"')
}

/** 再转义一层，使 JSX 文本能安全地作为 AppleScript 字符串字面量（反斜杠与双引号）。 */
function escapeForAppleScript(text: string): string {
  return text.replace(/\\/g, '\\\\').replace(/"/g, '\\"')
}

/**
 * 通过 do javascript 在后台打开文档，再用 System Events 调起 Portraiture 4 滤镜。
 * - 用脚本式 `app.open()` 打开图像（作为内联 JSX 文本传入，不用 POSIX file 引用——
 *   Photoshop 的 do javascript 对文件引用会报 -1728 “不能获得 file”）。脚本式 open 不经过
 *   Camera Raw（仅文件关联/打开对话框/Bridge 才会），加上上游已转码为 PNG，彻底规避 ACR 拦截。
 * - 不对 Photoshop 主程序 activate，避免把“Photoshop 窗口页面”推到前台；仅在点菜单的瞬间置前。
 * - Camera Raw 兜底：若用户偏好仍弹出 ACR，点其「打开 / Open」进入文档后再调滤镜。
 */
function buildLaunchScript(pngPath: string): string {
  const openJsx = `try { app.open(new File("${escapeForJsx(pngPath)}")); } catch (e) {}`
  return `on run
  tell application id "com.adobe.Photoshop"
    do javascript "${escapeForAppleScript(openJsx)}"
  end tell
  delay 0.8
  tell application "System Events"
    set psProcess to first process whose bundle identifier is "com.adobe.Photoshop"
    set frontmost of psProcess to true
    tell psProcess
      if (exists window "Camera Raw") then
        try
          click button "打开" of window "Camera Raw"
        on error
          try
            click button "Open" of window "Camera Raw"
          end try
        end try
        delay 0.5
      end if
      if exists menu bar item "滤镜" of menu bar 1 then
        set filterBar to menu bar item "滤镜" of menu bar 1
      else
        set filterBar to menu bar item "Filter" of menu bar 1
      end if
      set portraitureItem to first menu item of menu 1 of menu item "Imagenomic" of menu 1 of filterBar whose name starts with "Portraiture 4"
      click portraitureItem
    end tell
  end tell
  return "ok"
end run`
}

async function pathExists(path: string): Promise<boolean> {
  try { await access(path); return true } catch { return false }
}

export async function findPhotoshopHost(applicationsRoot = '/Applications'): Promise<{ app?: string; plugin?: string }> {
  let names: string[] = []
  try { names = await readdir(applicationsRoot) } catch { return {} }
  const versions = names.filter((name) => /^Adobe Photoshop(?: \d{4})?$/.test(name)).sort().reverse()
  let appPath: string | undefined
  for (const name of versions) {
    const candidate = join(applicationsRoot, name, `${name}.app`)
    if (await pathExists(candidate)) { appPath = candidate; break }
  }
  if (!appPath) return {}
  const pluginCandidates = [
    join(applicationsRoot, 'Imagenomic', 'Portraiture 4 Plug-in', 'Portraiture4.plugin'),
    '/Library/Application Support/Adobe/Plug-Ins/CC/Imagenomic/Portraiture 4 Plug-in11'
  ]
  for (const candidate of pluginCandidates) {
    if (await pathExists(candidate)) return { app: appPath, plugin: candidate }
  }
  return { app: appPath }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function validSchema(value: unknown): value is RetouchPluginSchema {
  if (!isRecord(value) || typeof value.title !== 'string') return false
  if (!Array.isArray(value.groups) || !Array.isArray(value.controls) || !Array.isArray(value.presets)) return false
  return value.groups.every((group) => isRecord(group) && typeof group.id === 'string' && typeof group.title === 'string') &&
    value.controls.every((control) => isRecord(control) && typeof control.key === 'string' && typeof control.label === 'string' &&
      (control.type === 'slider' || control.type === 'segment') && typeof control.group === 'string') &&
    value.presets.every((preset) => isRecord(preset) && typeof preset.id === 'string' && typeof preset.name === 'string' && isRecord(preset.values))
}

function readPlistString(xml: string, key: string): string | undefined {
  const escaped = key.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
  return xml.match(new RegExp(`<key>\\s*${escaped}\\s*</key>\\s*<string>([^<]+)</string>`))?.[1]?.trim()
}

async function appMetadata(path: string): Promise<{ bundle_identifier?: string; name?: string }> {
  if (extname(path).toLowerCase() !== '.app') return {}
  try {
    const plistPath = join(path, 'Contents', 'Info.plist')
    const { stdout: plist } = await execFileAsync('/usr/bin/plutil', ['-convert', 'xml1', '-o', '-', plistPath], {
      timeout: 10_000,
      maxBuffer: 1024 * 1024
    })
    return {
      bundle_identifier: readPlistString(plist, 'CFBundleIdentifier'),
      name: readPlistString(plist, 'CFBundleDisplayName') ?? readPlistString(plist, 'CFBundleName')
    }
  } catch {
    return {}
  }
}

const SIGNABLE_BUNDLES = new Set(['.app', '.plugin', '.bundle'])

async function signature(path: string): Promise<ImportedPluginDto['signature']> {
  if (process.platform !== 'darwin') return 'unchecked'
  // 仅对 macOS 代码签名包验签；.dmg/.pkg/.exe/.zip 等安装包不是签名包，跳过避免误报“签名异常”。
  if (!SIGNABLE_BUNDLES.has(extname(path).toLowerCase())) return 'unchecked'
  try {
    await execFileAsync('/usr/bin/codesign', ['--verify', '--deep', '--strict', path], { timeout: 10_000 })
    return 'valid'
  } catch (reason) {
    const detail = typeof reason === 'object' && reason !== null && 'stderr' in reason
      ? String((reason as { stderr?: unknown }).stderr ?? '')
      : ''
    return /not signed at all/i.test(detail) ? 'unsigned' : 'invalid'
  }
}

function parseManifestObject(value: unknown): { name?: string; vendor?: string; kind?: RetouchPluginKind; schema?: RetouchPluginSchema } {
  if (!isRecord(value)) return {}
  const candidate = isRecord(value.plugin) ? value.plugin : value
  const schema = validSchema(candidate.schema) ? candidate.schema : undefined
  return {
    name: typeof candidate.name === 'string' ? candidate.name : undefined,
    vendor: typeof candidate.vendor === 'string' ? candidate.vendor : undefined,
    kind: candidate.kind === 'portraiture' || candidate.kind === 'retouch' ? candidate.kind : undefined,
    schema
  }
}

async function externalManifest(path: string): Promise<ReturnType<typeof parseManifestObject>> {
  try {
    if (extname(path).toLowerCase() === '.json') {
      return parseManifestObject(JSON.parse(await readFile(path, 'utf8')))
    }
    if (extname(path).toLowerCase() === '.zip' || extname(path).toLowerCase() === '.pixplugin') {
      const zip = new AdmZip(path)
      const entry = zip.getEntries().find((item) => /(^|\/)pixpilot-plugin\.json$/i.test(item.entryName) && !item.isDirectory)
      if (entry && entry.header.size <= 1024 * 1024) return parseManifestObject(JSON.parse(entry.getData().toString('utf8')))
    }
  } catch {
    // 格式错误交由通用兼容适配器展示，导入过程不执行包内代码。
  }
  return {}
}

async function readImported(): Promise<ImportedPluginDto[]> {
  try {
    const data = JSON.parse(await readFile(manifestPath(), 'utf8'))
    return Array.isArray(data) ? (data as ImportedPluginDto[]) : []
  } catch {
    return []
  }
}

async function saveImported(items: ImportedPluginDto[]): Promise<void> {
  await mkdir(pluginRoot(), { recursive: true })
  await writeFile(manifestPath(), JSON.stringify(items, null, 2), 'utf8')
}

/** 根据安装包/插件包路径识别厂商与控件 schema 类型。 */
export function classifyPluginPath(path: string): { kind: RetouchPluginKind; vendor?: string; name: string; adapter: PluginAdapter } {
  const low = path.toLowerCase()
  const rawName = parse(basename(path)).name.replace(/[\u0000-\u001f]/g, '').trim()
  if (/portraiture|imagenomic/.test(low)) {
    return { kind: 'portraiture', vendor: 'Imagenomic', name: rawName || 'Portraiture', adapter: 'photoshop' }
  }
  const native = /\.(dylib|so|dll|bundle|pixplugin)$/i.test(path)
  return { kind: 'retouch', name: rawName || '修图插件', adapter: native ? 'pixpilot-native' : 'manifest' }
}

export async function importPluginPaths(
  paths: string[],
  existing: ImportedPluginDto[],
  managedRoot?: string
): Promise<{ imported: ImportedPluginDto[]; skipped: number }> {
  const imported: ImportedPluginDto[] = []
  let skipped = 0
  for (const path of paths) {
    const extension = extname(path).toLowerCase()
    if (!ALLOWED_EXTENSIONS.has(extension)) { skipped += 1; continue }
    try { await access(path) } catch { skipped += 1; continue }
    const duplicate = [...existing, ...imported].some((item) => item.source_path === path || item.original_source_path === path)
    if (duplicate) { skipped += 1; continue }
    const detected = classifyPluginPath(path)
    const [metadata, manifest, verified] = await Promise.all([appMetadata(path), externalManifest(path), signature(path)])
    const id = randomUUID()
    let storedPath = path
    if (managedRoot) {
      const itemRoot = join(managedRoot, id)
      storedPath = join(itemRoot, basename(path))
      try {
        await mkdir(itemRoot, { recursive: true })
        await cp(path, storedPath, { recursive: true, errorOnExist: true, force: false })
      } catch {
        await rm(itemRoot, { recursive: true, force: true })
        skipped += 1
        continue
      }
    }
    imported.push({
      id,
      name: manifest.name ?? metadata.name ?? detected.name,
      kind: manifest.kind ?? detected.kind,
      vendor: manifest.vendor ?? detected.vendor,
      imported_at: new Date().toISOString(),
      source: basename(path),
      source_path: storedPath,
      original_source_path: managedRoot ? path : undefined,
      managed: Boolean(managedRoot),
      bundle_identifier: metadata.bundle_identifier,
      format: extension.slice(1),
      adapter: manifest.schema ? 'manifest' : detected.adapter,
      signature: verified,
      schema: manifest.schema
    })
  }
  return { imported, skipped }
}

export function register(sidecar: SidecarManager): void {
  // V1 预留：列出引擎已注册的 5 类插件（导入/导出/修图/模型/工作流）
  ipcMain.handle(IPC.pluginsList, () => sidecar.json('/plugins'))

  ipcMain.handle(IPC.pluginsImported, async () => ({ plugins: await readImported() }))

  ipcMain.handle(IPC.pluginsImport, async (): Promise<PluginImportResult> => {
    const result = await dialog.showOpenDialog({
      title: '导入修图插件（如 Portraiture Installer）',
      // 注意：不要使用 treatPackageAsDirectory —— 它会把 .app/.plugin/.bundle 当作目录进入，
      // 导致无法把 Portraiture Installer.app（及 .plugin 增效工具包）整体选中并导入。
      properties: ['openFile', 'multiSelections'],
      filters: [
        { name: '修图插件 / 安装包', extensions: ['app', 'plugin', 'bundle', '8bf', 'aip', 'dylib', 'so', 'dll', 'zip', 'json', 'pixplugin', 'pkg', 'mpkg', 'dmg', 'exe', 'msi'] },
        { name: '全部文件', extensions: ['*'] }
      ]
    })
    const existing = await readImported()
    if (result.canceled) return { plugins: existing, imported: 0, skipped: 0, canceled: true }

    const { imported, skipped } = await importPluginPaths(result.filePaths, existing, join(pluginRoot(), 'bundles'))
    const next = [...imported, ...existing]
    await saveImported(next)
    return { plugins: next, imported: imported.length, skipped }
  })

  ipcMain.handle(IPC.pluginsDelete, async (_e, id: string) => {
    const current = await readImported()
    const removed = current.find((item) => item.id === id)
    if (removed?.managed) await rm(join(pluginRoot(), 'bundles', id), { recursive: true, force: true })
    const next = current.filter((item) => item.id !== id)
    await saveImported(next)
    return { plugins: next }
  })

  ipcMain.handle(IPC.pluginsLaunch, async (_e, request: PluginLaunchRequest): Promise<PluginLaunchResult> => {
    const plugin = (await readImported()).find((item) => item.id === request.plugin_id)
    if (!plugin) throw new Error('插件不存在或已被删除')
    if (plugin.adapter !== 'photoshop') throw new Error('该插件不是 Photoshop 托管插件')
    if (!Number.isInteger(request.photo_id) || request.photo_id <= 0) {
      return { launched: false, host: 'photoshop', code: 'photo_required', message: '请先选择一张照片' }
    }
    const host = await findPhotoshopHost()
    if (!host.app) {
      return { launched: false, host: 'photoshop', code: 'photoshop_missing', message: '未检测到 Adobe Photoshop，无法调用 Portraiture 4' }
    }
    if (!host.plugin) {
      return { launched: false, host: 'photoshop', code: 'plugin_missing', message: 'Photoshop 中未安装 Portraiture 4，无法使用该功能' }
    }
    const rendered = await sidecar.json<{ path: string }>('/editor/render', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ photo_id: request.photo_id, params: request.params ?? {} })
    })
    try {
      // 统一转码为 PNG：PNG 不是 raw，且后续用脚本式 app.open 打开，彻底规避 Camera Raw 拦截 jpg/raw。
      const sourceImage = nativeImage.createFromPath(rendered.path)
      if (sourceImage.isEmpty()) throw new Error('无法准备 Portraiture 临时图像')
      const tempDir = join(app.getPath('temp'), 'PixPilotAI', 'portraiture')
      await mkdir(tempDir, { recursive: true })
      const stamp = `${request.photo_id}-${Date.now()}`
      const photoshopInput = join(tempDir, `photo-${stamp}.png`)
      await writeFile(photoshopInput, sourceImage.toPNG())
      // 即便 Photoshop 未运行，do javascript 也会在后台拉起它；无需先 open -a 主程序。
      // 菜单动作会一直阻塞到 Portraiture 对话框关闭，因此分离子进程后立即把控制权还给 PixPilot；
      // 但若脚本很快异常退出（如 Photoshop 不可达、辅助功能未授权），用 stderr 给出可操作的提示。
      await new Promise<void>((resolve, reject) => {
        const child = spawn('/usr/bin/osascript', ['-e', buildLaunchScript(photoshopInput)], {
          detached: true,
          stdio: ['ignore', 'ignore', 'pipe']
        })
        let stderr = ''
        child.stderr?.on('data', (chunk) => { stderr += String(chunk) })
        // 存活超过该时长视为 Portraiture 对话框已弹出（菜单动作阻塞中），交还控制权。
        const timer = setTimeout(() => { child.removeAllListeners(); child.stderr?.removeAllListeners(); child.unref(); resolve() }, 1500)
        child.once('error', (error) => { clearTimeout(timer); reject(error) })
        child.once('exit', (code) => {
          clearTimeout(timer)
          if (code && code !== 0) reject(new Error(stderr.trim() || `osascript exited ${code}`))
          else resolve()
        })
      })
      return { launched: true, host: 'photoshop', message: '已在后台调起 Portraiture 4 原生窗口' }
    } catch (reason) {
      const detail = typeof reason === 'object' && reason !== null && 'stderr' in reason
        ? String((reason as { stderr?: unknown }).stderr ?? '').trim()
        : reason instanceof Error ? reason.message.trim() : ''
      // -25211 / not allowed assistive access：macOS 辅助功能（Accessibility）未授权，无法用菜单调起滤镜。
      if (/-25211|assistive access|辅助/.test(detail)) {
        return {
          launched: false,
          host: 'photoshop',
          code: 'accessibility_denied',
          message: '系统未授权“辅助功能”，无法自动调起 Portraiture 4。请在 系统设置 › 隐私与安全性 › 辅助功能 中勾选 PixPilotAI 后重试。'
        }
      }
      return { launched: false, host: 'photoshop', code: 'launch_failed', message: detail || 'Photoshop 启动失败，无法调用 Portraiture 4' }
    }
  })

}
