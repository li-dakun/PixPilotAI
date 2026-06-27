import { contextBridge, ipcRenderer, webUtils } from "electron";
import { IPC, type DesktopApi } from "@pixpilot/contracts";

// 类型化的安全桥：方法名与 IPC 通道名均来自 @pixpilot/contracts（单一来源）。
const api: DesktopApi = {
  getPathForFile: (file) => webUtils.getPathForFile(file),
  pickFolder: () => ipcRenderer.invoke(IPC.pickFolder),
  sidecarInfo: () => ipcRenderer.invoke(IPC.sidecarInfo),
  showPhotoContextMenu: (path) =>
    ipcRenderer.invoke(IPC.photoContextMenu, path),
  startScan: (root) => ipcRenderer.invoke(IPC.scanStart, root),
  scanStatus: (jobId) => ipcRenderer.invoke(IPC.scanStatus, jobId),
  listPhotos: (root, afterId, limit, order = "id") =>
    ipcRenderer.invoke(IPC.photosList, root, afterId, limit, order),
  runCluster: (root, opts) =>
    ipcRenderer.invoke(IPC.clusterRun, root, opts ?? {}),
  listGroups: (root) => ipcRenderer.invoke(IPC.groupsList, root),
  getPhotoDetail: (id) => ipcRenderer.invoke(IPC.photoDetail, id),
  rescore: (root) => ipcRenderer.invoke(IPC.photosRescore, root),
  listModels: () => ipcRenderer.invoke(IPC.modelsStatus),
  setDeepModels: (enabled) => ipcRenderer.invoke(IPC.modelsDeep, enabled),
  getModelPacks: () => ipcRenderer.invoke(IPC.modelsPacks),
  downloadModelPack: (pack) => ipcRenderer.invoke(IPC.modelsDownloadPack, pack),
  selectModelPack: (pack) => ipcRenderer.invoke(IPC.modelsSelectPack, pack),
  getModelConfig: () => ipcRenderer.invoke(IPC.modelsConfig),
  saveModelConfig: (weights) =>
    ipcRenderer.invoke(IPC.modelsSaveConfig, weights),
  trainPreference: (root) => ipcRenderer.invoke(IPC.preferenceTrain, root),
  exportPhotos: (ids, label) =>
    ipcRenderer.invoke(IPC.photosExport, ids, label),
  retouchPhoto: (payload) => ipcRenderer.invoke(IPC.photoRetouch, payload),
  editorRender: (payload) => ipcRenderer.invoke(IPC.editorRender, payload),
  reweight: (opts) => ipcRenderer.invoke(IPC.photosReweight, opts),
  getScoringRules: () => ipcRenderer.invoke(IPC.scoringRulesGet),
  saveScoringRules: (root, rules) =>
    ipcRenderer.invoke(IPC.scoringRulesSave, root, rules),
  setStatus: (root, ids, status) =>
    ipcRenderer.invoke(IPC.photosStatus, root, ids, status),
  setFavorite: (ids, favorite) =>
    ipcRenderer.invoke(IPC.photosFavorite, ids, favorite),
  deletePhotos: (ids) => ipcRenderer.invoke(IPC.photosDelete, ids),
  listAlbums: () => ipcRenderer.invoke(IPC.albumsList),
  deleteAlbum: (albumId) => ipcRenderer.invoke(IPC.albumsDelete, albumId),
  rebuildCategories: (root) => ipcRenderer.invoke(IPC.categoriesRebuild, root),
  listTimeline: (root, gapMinutes = 30) =>
    ipcRenderer.invoke(IPC.timelineList, root, gapMinutes),
  listPlugins: () => ipcRenderer.invoke(IPC.pluginsList),
  listPresets: () => ipcRenderer.invoke(IPC.presetsList),
  importPresets: () => ipcRenderer.invoke(IPC.presetsImport),
  renamePreset: (id, name) => ipcRenderer.invoke(IPC.presetsRename, id, name),
  deletePreset: (id) => ipcRenderer.invoke(IPC.presetsDelete, id),
  inspectPreset: (id) => ipcRenderer.invoke(IPC.presetsInspect, id),
  listImportedPlugins: () => ipcRenderer.invoke(IPC.pluginsImported),
  importPlugins: () => ipcRenderer.invoke(IPC.pluginsImport),
  deletePlugin: (id) => ipcRenderer.invoke(IPC.pluginsDelete, id),
  launchPlugin: (request) => ipcRenderer.invoke(IPC.pluginsLaunch, request),
};

contextBridge.exposeInMainWorld("api", api);
