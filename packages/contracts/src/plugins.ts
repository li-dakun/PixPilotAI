// 插件契约（TS 侧）：镜像 engine 的 pixpilot_engine/plugins/contracts.py。
// V1 预留 5 类扩展点：导入 / 导出 / 修图 / 模型 / 工作流。

export type PluginType = 'import' | 'export' | 'retouch' | 'model' | 'workflow'

export interface PluginManifest {
  id: string
  type: PluginType
  name: string
  version: string
  description: string
  capabilities: string[]
  builtin: boolean
}

export interface PluginsList {
  types: PluginType[]
  groups: Record<PluginType, PluginManifest[]>
  count: number
}

// 修图插件（参照 Portraiture）：可导入、选中后应用到照片、弹框内按 schema 调整。
export type RetouchPluginKind = 'portraiture' | 'retouch'

export type PluginAdapter = 'photoshop' | 'pixpilot-native' | 'manifest'
export type PluginControlType = 'slider' | 'segment'

export interface PluginControlOption {
  id: string
  label: string
  values: Record<string, number>
}

export interface PluginControlSchema {
  key: string
  label: string
  type: PluginControlType
  group: string
  min?: number
  max?: number
  step?: number
  unit?: string
  default?: number
  options?: PluginControlOption[]
}

export interface PluginGroupSchema {
  id: string
  title: string
  toggle_key?: string
  default_on?: boolean
  alternate_toggle?: { key: string; on: string; off: string }
}

export interface PluginPresetSchema {
  id: string
  name: string
  values: Record<string, number>
}

/** 外部插件可在 pixpilot-plugin.json 中声明的参数面板。 */
export interface RetouchPluginSchema {
  title: string
  groups: PluginGroupSchema[]
  controls: PluginControlSchema[]
  presets: PluginPresetSchema[]
}

/** 已导入/内置的修图插件条目（持久化在 userData/plugins/manifest.json）。 */
export interface ImportedPluginDto {
  id: string
  name: string
  /** 决定弹框里渲染哪套控件 schema 及默认预设。 */
  kind: RetouchPluginKind
  vendor?: string
  builtin?: boolean
  imported_at: string
  /** 导入来源（安装包/插件包路径的可读名）。 */
  source?: string
  /** 仅保存用户选择的外部位置，不把商业插件或安装器复制进应用包。 */
  source_path?: string
  original_source_path?: string
  managed?: boolean
  bundle_identifier?: string
  format?: string
  adapter?: PluginAdapter
  signature?: 'valid' | 'invalid' | 'unsigned' | 'unchecked'
  schema?: RetouchPluginSchema
}

export interface PluginImportResult {
  plugins: ImportedPluginDto[]
  imported: number
  skipped: number
  canceled?: boolean
}

export interface PluginLaunchRequest {
  plugin_id: string
  photo_id: number
  params?: Record<string, number | string>
}

export interface PluginLaunchResult {
  launched: boolean
  host: 'photoshop'
  code?:
    | 'photoshop_missing'
    | 'plugin_missing'
    | 'photo_required'
    | 'launch_failed'
    | 'accessibility_denied'
    | 'no_result'
    | 'ingest_failed'
  message: string
  /** Portraiture 应用后写回项目的修图结果（引擎相对地址，如 /retouched/ed-3-port-xxx.jpg）。 */
  result_url?: string
}
