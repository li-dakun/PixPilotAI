// 跨进程 IPC 契约：通道名常量 + 渲染进程可见的 window.api 形状（DesktopApi）。
// main(注册 handler) 与 preload(invoke) 共用 IPC 通道名，单一来源避免漂移。
import type {
  AlbumDto,
  Capability,
  ClusterResultDto,
  DeepModelResult,
  DeleteAlbumResult,
  DeletePhotosResult,
  EditorRenderPayload,
  EditorRenderResult,
  ExportResult,
  FavoriteResult,
  GroupListDto,
  ModelConfigDto,
  ModelPack,
  ModelsStatusDto,
  PackDownloadResult,
  PhotoDetailDto,
  PhotoListDto,
  PhotoStatus,
  PreferenceResult,
  RebuildCategoriesResult,
  RescoreResult,
  RetouchPayload,
  RetouchResult,
  ReweightOptions,
  ReweightResult,
  ScoringRules,
  ScoringRulesDto,
  ScanStatusDto,
  SidecarInfo,
  StatusResult,
  TimelineDto,
} from './dto'
import type { ImportedPluginDto, PluginImportResult, PluginLaunchRequest, PluginLaunchResult, PluginsList } from './plugins'

/** IPC 通道名（main/preload 共用）。 */
export const IPC = {
  pickFolder: 'dialog:pick-folder',
  sidecarInfo: 'sidecar:info',
  photoContextMenu: 'shell:photo-context-menu',
  scanStart: 'scan:start',
  scanStatus: 'scan:status',
  photosList: 'photos:list',
  clusterRun: 'cluster:run',
  groupsList: 'groups:list',
  photoDetail: 'photo:detail',
  photosRescore: 'photos:rescore',
  modelsStatus: 'models:status',
  modelsDeep: 'models:deep',
  modelsPacks: 'models:packs',
  modelsDownloadPack: 'models:download-pack',
  modelsSelectPack: 'models:select-pack',
  modelsConfig: 'models:config',
  modelsSaveConfig: 'models:save-config',
  preferenceTrain: 'preference:train',
  photosExport: 'photos:export',
  photoRetouch: 'photo:retouch',
  editorRender: 'editor:render',
  photosReweight: 'photos:reweight',
  scoringRulesGet: 'scoring:rules-get',
  scoringRulesSave: 'scoring:rules-save',
  photosStatus: 'photos:status',
  photosFavorite: 'photos:favorite',
  photosDelete: 'photos:delete',
  albumsList: 'albums:list',
  albumsDelete: 'albums:delete',
  categoriesRebuild: 'categories:rebuild',
  timelineList: 'timeline:list',
  pluginsList: 'plugins:list',
  presetsList: 'presets:list',
  presetsImport: 'presets:import',
  presetsRename: 'presets:rename',
  presetsDelete: 'presets:delete',
  presetsInspect: 'presets:inspect',
  pluginsImported: 'plugins:imported',
  pluginsImport: 'plugins:import',
  pluginsDelete: 'plugins:delete',
  pluginsLaunch: 'plugins:launch',
} as const

export type IpcChannel = (typeof IPC)[keyof typeof IPC]

export type PresetBrand = '尼康' | '佳能' | '索尼' | '富士' | '未分类'
export type PresetFormat = 'ncp' | 'np2' | 'np3' | 'pf2' | 'pf3' | 'cff' | 'cube' | '3dl' | 'lut' | 'look' | 'csp'

export interface ImportedPresetDto {
  id: string
  name: string
  brand: PresetBrand
  format: PresetFormat
  imported_at: string
  source_archive?: string
  detected_by?: 'extension' | 'content' | 'filename' | 'folder' | 'unknown'
  /** 持久化到本地预设库的绝对路径，渲染时据此真实解析该配置文件。 */
  stored_path?: string
}

export interface PresetImportResult {
  presets: ImportedPresetDto[]
  imported: number
  skipped: number
  canceled?: boolean
}

export interface PresetProfileDto {
  parsed: boolean
  source: 'exact' | 'approximate'
  notes: string[]
  values: Record<string, number>
  features: string[]
}

/** preload 通过 contextBridge 暴露给渲染进程的 API 形状。 */
export interface DesktopApi {
  getPathForFile(file: File): string
  pickFolder(): Promise<string | null>
  sidecarInfo(): Promise<SidecarInfo>
  /** 右键弹出原生菜单：在文件夹中显示该图片（打开所在目录并选中文件）。 */
  showPhotoContextMenu(path: string): Promise<void>
  startScan(root: string): Promise<{ job_id: string }>
  scanStatus(jobId: string): Promise<ScanStatusDto>
  listPhotos(
    root: string,
    afterId: number,
    limit: number,
    order?: 'id' | 'shot'
  ): Promise<PhotoListDto>
  runCluster(
    root: string,
    opts?: { window_seconds?: number; threshold?: number }
  ): Promise<ClusterResultDto>
  listGroups(root: string): Promise<GroupListDto>
  getPhotoDetail(id: number): Promise<PhotoDetailDto>
  rescore(root: string): Promise<RescoreResult>
  listModels(): Promise<ModelsStatusDto>
  setDeepModels(enabled: boolean): Promise<DeepModelResult>
  getModelPacks(): Promise<{ packs: ModelPack[]; capabilities: Capability[]; active_pack?: string }>
  downloadModelPack(pack: string): Promise<PackDownloadResult>
  selectModelPack(pack: string): Promise<PackDownloadResult>
  getModelConfig(): Promise<ModelConfigDto>
  saveModelConfig(weights: Record<string, number>): Promise<ModelConfigDto>
  trainPreference(root: string): Promise<PreferenceResult>
  exportPhotos(ids: number[], label: string): Promise<ExportResult>
  retouchPhoto(payload: RetouchPayload): Promise<RetouchResult>
  editorRender(payload: EditorRenderPayload): Promise<EditorRenderResult>
  reweight(opts: ReweightOptions): Promise<ReweightResult>
  /** 读取评分规则（三大维度及子类型权重 + 中文标签 + 默认值）。 */
  getScoringRules(): Promise<ScoringRulesDto>
  /** 保存评分规则；root 非空时对该相薄即时重算并返回 updated 张数。 */
  saveScoringRules(root: string, rules: ScoringRules): Promise<ScoringRulesDto>
  setStatus(root: string, ids: number[], status: PhotoStatus): Promise<StatusResult>
  setFavorite(ids: number[], favorite: boolean): Promise<FavoriteResult>
  /** 删除照片：清除库记录并永久删除原始文件与缩略图。 */
  deletePhotos(ids: number[]): Promise<DeletePhotosResult>
  listAlbums(): Promise<{ albums: AlbumDto[] }>
  deleteAlbum(albumId: number): Promise<DeleteAlbumResult>
  rebuildCategories(root: string): Promise<RebuildCategoriesResult>
  listTimeline(root: string, gapMinutes?: number): Promise<TimelineDto>
  /** V1 预留：列出 5 类扩展点下的内置/外置插件（UI 暂不渲染入口）。 */
  listPlugins(): Promise<PluginsList>
  /** 列出已导入/内置的修图插件（参照 Portraiture）。 */
  listImportedPlugins(): Promise<{ plugins: ImportedPluginDto[] }>
  /** 通过文件对话框导入修图插件（识别 Imagenomic Portraiture 安装包/插件包）。 */
  importPlugins(): Promise<PluginImportResult>
  /** 删除一个已导入修图插件（内置插件不可删）。 */
  deletePlugin(id: string): Promise<{ plugins: ImportedPluginDto[] }>
  launchPlugin(request: PluginLaunchRequest): Promise<PluginLaunchResult>
  listPresets(): Promise<{ presets: ImportedPresetDto[] }>
  importPresets(): Promise<PresetImportResult>
  /** 重命名一个已导入预设，返回更新后的完整列表。 */
  renamePreset(id: string, name: string): Promise<{ presets: ImportedPresetDto[] }>
  /** 删除一个已导入预设（含本地文件），返回更新后的完整列表。 */
  deletePreset(id: string): Promise<{ presets: ImportedPresetDto[] }>
  inspectPreset(id: string): Promise<PresetProfileDto>
}
