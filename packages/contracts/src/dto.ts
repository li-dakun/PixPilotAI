// PixPilotAI 跨进程数据契约（DTO）。
// 单一来源：main / preload / renderer 统一从 @pixpilot/contracts 引用。
// 由原 renderer/src/types.ts 提升而来。

export type PhotoStatus = 'none' | 'pick' | 'maybe' | 'reject'

export interface PhotoDto {
  id: number
  path: string
  filename: string
  ext: string
  size: number
  width: number | null
  height: number | null
  shot_at: string | null
  camera: string | null
  thumb_ok: number
  status: PhotoStatus
  category: string | null
  favorite: number
  album_id: number | null
  like_prob: number | null
  sharpness: number | null
  exposure: number | null
  total: number | null
  grade: string | null
  composition: number | null
  aesthetic: number | null
  problem_count: number
  problem_types: string[]
  problem_groups: string[]
  problem_labels: string[]
}

export interface PreferenceWeight {
  label: string
  weight: number
}

export interface PreferenceResult {
  ok: boolean
  positive: number
  negative: number
  min?: number
  accuracy?: number
  weights?: PreferenceWeight[]
  insights?: string
  scored?: number
}

export interface ExportResult {
  exported: number
  skipped: number
  label: string
  dirs: string[]
}

export interface ReweightOptions {
  root: string
  technical: number
  composition: number
  aesthetic: number
  specialized?: number
  reset?: boolean
}

export interface ReweightResult {
  updated: number
}

/** 评分规则组：维度键 → 权重百分比（前端以滑杆调整）。 */
export type ScoringRuleGroup = Record<string, number>

/** 评分规则配置：general=三大维度相对权重；其余为各维度子类型权重。 */
export interface ScoringRules {
  general: ScoringRuleGroup
  technical: ScoringRuleGroup
  composition: ScoringRuleGroup
  aesthetic: ScoringRuleGroup
}

export interface ScoringRulesDto {
  rules: ScoringRules
  /** 各组子类型的中文标签，由引擎下发，前端直接渲染。 */
  labels: Record<keyof ScoringRules, Record<string, string>>
  defaults: ScoringRules
  /** 是否已被用户自定义（false 时引擎沿用场景自适应权重）。 */
  customized: boolean
  /** 保存时即时重算的照片数（仅 save 返回）。 */
  updated?: number
}

export interface AlbumDto {
  id: number
  name: string
  path: string
  created_at: number
  photo_count: number
  pick_count: number
  fav_count: number
}

export interface TimelineMemberDto {
  id: number
  filename: string
  thumb_ok: number
  total: number | null
}

export interface TimelineSegmentDto {
  index: number
  start: string
  end: string
  count: number
  rep_photo_id: number
  members: TimelineMemberDto[]
}

export interface TimelineDto {
  segments: TimelineSegmentDto[]
  total: number
  gap_minutes: number
}

export interface ScanStatusDto {
  id: string
  root: string
  state: 'running' | 'done' | 'error'
  phase?: 'indexing' | 'analyzing' | 'done'
  total: number
  total_found?: number
  done: number
  indexed?: number
  analyzed?: number
  deleted?: number
  current: string | null
  error: string | null
  warning?: string | null
}

export interface SidecarInfo {
  port: number
  ready: boolean
  caps: { rawpy?: boolean; heif?: boolean; gpu?: GpuStatus }
}

export interface PhotoListDto {
  photos: PhotoDto[]
  last_id: number
}

export interface GroupMemberDto {
  id: number
  filename: string
  thumb_ok: number
  rank: number
  status: PhotoStatus
  total: number | null
}

export interface GroupDto {
  id: number
  kind: string
  rep_photo_id: number
  size: number
  shot_at: string | null
  span_seconds: number
  members: GroupMemberDto[]
}

export interface GroupListDto {
  groups: GroupDto[]
  total: number
}

export interface ClusterResultDto {
  groups: number
  grouped_photos: number
  ungrouped: number
  total: number
  pick: number
  maybe: number
  reject: number
}

export interface PhotoExif {
  camera?: string
  lens?: string
  fnumber?: number
  shutter?: string
  iso?: number
  focal?: number
}

export interface PhotoGroupRef {
  group_id: number
  size: number
  rep_photo_id: number
  rank: number
}

export interface TechnicalScore {
  score: number
  sharpness: number
  exposure: number
  color: number
  white_balance: number
  noise: number
  dynamic_range: number
}

export interface CompositionScore {
  score: number
  subject: number
  balance: number
  guide: number
  space: number
  layers: number
}

export interface AestheticScore {
  score: number
  color_aesthetic: number
  light: number
  mood: number
  style: number | null
  creativity: number | null
}

export interface SpecializedScore {
  label: string | null
  score: number | null
  pending: boolean
  source?: string
  conclusion?: string
}

export interface DeepModelScore {
  name: string
  doc_model: string
  target: string
  weight_percent: number
  status: 'missing' | 'inferencing' | 'score' | 'error'
  score: number | null
  message: string
}

export interface ProblemItem {
  type: string
  group: string
  label: string
  severity: '轻度' | '中度' | '严重'
  score: number
  penalty: number
  hint: string
}

export interface AnalysisPipeline {
  scene_category: string | null
  composition_score: number
  aesthetic_score: number
  emotion_score: number
  narrative_score: number
  moment_score?: number
  total_score: number
  auto_pick: boolean
}

/** 深度软维度（情绪 / 叙事 / 决定性瞬间）：CLIP 零样本评分。 */
export interface SoftDimension {
  score: number
  source?: string
}

export interface ModelStatusItem {
  name: string
  doc_model: string
  target: string
  runtime: string
  weights_file: string
  available: boolean
  loaded: boolean
  error: string | null
  note: string
  weight_percent: number
  enabled_in_mix: boolean
  provider: string | null
}

export interface GpuStatus {
  supported: boolean
  hardware: string[]
  providers: string[]
  message: string
  notes: string[]
}

export interface PackFile {
  path: string
  label: string
  size: number | null
  built: boolean
  present: boolean
}

export interface ModelPack {
  key: string
  name: string
  tier: 'basic' | 'pro'
  desc: string
  capabilities: string[]
  files: PackFile[]
  present: number
  total: number
  status: 'ready' | 'partial' | 'available'
  download_size: number
  downloadable: boolean
}

export interface Capability {
  key: string
  label: string
  model: string
  pack: 'basic' | 'pro'
  state: 'ready' | 'download' | 'planned' | 'missing'
  note?: string
}

export interface PackDownloadResult {
  ok: boolean
  downloaded?: string[]
  failed?: { path: string; error: string }[]
  needs_download?: boolean
  /** Pro 增强版需 GPU：当前电脑不支持 GPU 时禁止下载/切换，置为 true。 */
  gpu_unsupported?: boolean
  gpu?: GpuStatus
  reason?: string
  active_pack?: string
  packs: ModelPack[]
  capabilities: Capability[]
}

export interface ModelsStatusDto {
  models: ModelStatusItem[]
  ready: number
  total: number
  engine: string
  deep_enabled: boolean
  gpu: GpuStatus
  model_weights: Record<string, number>
  weight_total: number
  packs?: ModelPack[]
  capabilities?: Capability[]
  active_pack?: string
}

export interface DeepModelResult extends ModelsStatusDto {
  enabled: boolean
  ok: boolean
  reason: string
}

export interface ModelConfigDto {
  ok: boolean
  reason?: string
  weights: Record<string, number>
  total: number
  models: ModelStatusItem[]
}

export interface FaceItem {
  score: number
  area_ratio: number
  openness: number
  closed: boolean
  sharp: number
  sex?: string
  age?: number | null
}

export interface FaceInfo {
  face_count: number
  main_face_ratio?: number
  main_openness?: number
  min_openness?: number
  closed_count?: number
  any_closed?: boolean
  main_sharp?: number
  faces?: FaceItem[]
  recognition?: boolean
}

export interface ScoreDetail {
  total: number
  grade: string
  mode: string
  engine: string
  technical: TechnicalScore
  composition: CompositionScore
  aesthetic: AestheticScore
  specialized: SpecializedScore
  weights: Record<string, number>
  tags: string[]
  problems: ProblemItem[]
  problem_count: number
  problem_penalty: number
  pipeline?: AnalysisPipeline
  deep_models?: DeepModelScore[]
  face?: FaceInfo
  emotion?: SoftDimension
  narrative?: SoftDimension
  moment?: SoftDimension
}

export interface RescoreResult {
  rescored: number
  total: number
}

export interface PhotoDetailDto {
  id: number
  path: string
  filename: string
  ext: string
  size: number
  width: number | null
  height: number | null
  shot_at: string | null
  camera: string | null
  status: PhotoStatus
  category: string | null
  favorite: number
  album_name: string | null
  sharpness: number | null
  exposure: number | null
  total: number | null
  exif: PhotoExif
  group: PhotoGroupRef | null
  scores: ScoreDetail | null
}

export interface StatusResult {
  updated: number
  counts: Partial<Record<PhotoStatus, number>>
}

export interface FavoriteResult {
  updated: number
  favorite: boolean
}

export interface DeleteAlbumResult {
  deleted: boolean
  photo_count: number
  path: string
}

export interface DeletePhotosResult {
  deleted: number
}

export interface RebuildCategoriesResult {
  updated: number
  total: number
}

export interface RetouchPayload {
  photo_id: number
  recipe: string
  values: Record<string, number>
  prompt?: string
  export?: boolean
}

export interface RetouchResult {
  ok: boolean
  photo_id: number
  filename: string
  url: string
  path: string
  export_path?: string | null
  recipe: string
}

export interface EditorRenderPayload {
  photo_id: number
  params: Record<string, number | string>
  export?: boolean
  export_folder?: string
}

export interface EditorRenderResult {
  ok: boolean
  photo_id: number
  filename: string
  url: string
  path: string
  export_path?: string | null
}
