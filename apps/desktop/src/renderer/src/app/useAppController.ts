// App 控制器：集中承载全部 state / effect / 业务 handler / 派生值。
// 由 App 调用并经 AppStoreContext 提供给各视图切片（store 模式）。
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import type {
  AlbumDto,
  ClusterResultDto,
  GroupDto,
  PhotoDetailDto,
  PhotoDto,
  PhotoStatus,
  ScanStatusDto,
  ModelsStatusDto,
  PreferenceResult,
  DeepModelResult,
  ModelConfigDto,
  ScoringRulesDto,
  ScoringRules,
  SidecarInfo,
  TimelineSegmentDto,
} from "@pixpilot/contracts";
import type {
  View,
  CompareMode,
  RetouchModule,
  RetouchRecipe,
  RetouchFilter,
  Filter,
  SortBy,
  Counts,
  DuelState,
} from "../shared/viewTypes";
import {
  RETOUCH_CONTROLS,
  RETOUCH_INITIAL_VALUES,
  SMART_CATEGORIES,
  PROBLEM_GROUPS,
  MAX_IMPORT_PHOTOS,
} from "../shared/constants";
import { photoMatches, countStatuses } from "../shared/photo";

export function useAppController() {
  const [info, setInfo] = useState<SidecarInfo | null>(null);
  const [root, setRoot] = useState<string | null>(null);
  const [photos, setPhotos] = useState<PhotoDto[]>([]);
  const [job, setJob] = useState<ScanStatusDto | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  const [view, setView] = useState<View>("project");
  const [albumNavOpen, setAlbumNavOpen] = useState(true);
  const [selectionNavOpen, setSelectionNavOpen] = useState(false);
  const [selectionOverviewOpen, setSelectionOverviewOpen] = useState(true);
  const [smartCategoryOpen, setSmartCategoryOpen] = useState(true);
  const [problemNavOpen, setProblemNavOpen] = useState(true);
  const [filter, setFilter] = useState<Filter>("all");
  const [sortBy, setSortBy] = useState<SortBy>("total");
  const [gridColumns, setGridColumns] = useState(4);
  const [search, setSearch] = useState("");
  const [groups, setGroups] = useState<GroupDto[]>([]);
  const [cluster, setCluster] = useState<ClusterResultDto | null>(null);
  const [clustering, setClustering] = useState(false);
  const [counts, setCounts] = useState<Counts>({});
  const [albums, setAlbums] = useState<AlbumDto[]>([]);
  const [timeline, setTimeline] = useState<TimelineSegmentDto[]>([]);
  const [timelineGap, setTimelineGap] = useState(15);
  const [compareIds, setCompareIds] = useState<number[]>([]);
  const [compareSource, setCompareSource] = useState("");
  const [compareMode, setCompareMode] = useState<CompareMode>("side");
  const [compareZoom, setCompareZoom] = useState(false);
  const [compareColumns, setCompareColumns] = useState(2);
  const [detailCollapsed, setDetailCollapsed] = useState(false);
  const [duel, setDuel] = useState<DuelState | null>(null);
  const [retouchRecipe, setRetouchRecipe] = useState<RetouchRecipe>("natural");
  const [retouchModule, setRetouchModule] = useState<RetouchModule>("portrait");
  const [retouchValues, setRetouchValues] = useState<Record<string, number>>(
    RETOUCH_INITIAL_VALUES,
  );
  const [retouchSplit, setRetouchSplit] = useState(58);
  const [retouchMask, setRetouchMask] = useState(false);
  const [retouchPrompt, setRetouchPrompt] = useState(
    "把这组婚礼人像修成自然清透风格，皮肤干净但保留质感，背景轻微虚化",
  );
  const [retouchExportOpen, setRetouchExportOpen] = useState(false);
  const [retouchExportPreset, setRetouchExportPreset] = useState<
    "large" | "social" | "proof"
  >("large");
  const [retouchToast, setRetouchToast] = useState<string | null>(null);
  const [retouchBusy, setRetouchBusy] = useState(false);
  const [retouchResultUrl, setRetouchResultUrl] = useState<string | null>(null);
  const [retouchFilter, setRetouchFilter] = useState<RetouchFilter>("all");

  const [selected, setSelected] = useState<number | null>(null);
  const [detail, setDetail] = useState<PhotoDetailDto | null>(null);
  const [rescoring, setRescoring] = useState(false);
  const [modelsStatus, setModelsStatus] = useState<ModelsStatusDto | null>(
    null,
  );
  const [deepModelBusy, setDeepModelBusy] = useState(false);
  const [deepConfigOpen, setDeepConfigOpen] = useState(false);
  const [deepConfigDraft, setDeepConfigDraft] = useState<
    Record<string, number>
  >({});
  const [deepConfigModels, setDeepConfigModels] = useState<
    ModelsStatusDto["models"]
  >([]);
  const [packBusy, setPackBusy] = useState<string | null>(null);
  const [prefResult, setPrefResult] = useState<PreferenceResult | null>(null);
  const [prefTraining, setPrefTraining] = useState(false);
  const [prefActive, setPrefActive] = useState(false);
  const [rejectBannerHidden, setRejectBannerHidden] = useState(false);
  const [exportMsg, setExportMsg] = useState<string | null>(null);
  const [weightMode, setWeightMode] = useState<"default" | "custom">("default");
  const [showWeightModal, setShowWeightModal] = useState(false);
  const [customWeights, setCustomWeights] = useState({
    technical: 35,
    composition: 30,
    aesthetic: 20,
    specialized: 15,
  });
  const [showScoringModal, setShowScoringModal] = useState(false);
  const [scoringRules, setScoringRules] = useState<ScoringRulesDto | null>(null);
  const [reanalyzingKey, setReanalyzingKey] = useState<string | null>(null);
  const [analysisProgress, setAnalysisProgress] = useState<{
    active: boolean;
    label: string;
    percent: number;
    total: number;
  } | null>(null);
  const [previewId, setPreviewId] = useState<number | null>(null);
  const [previewZoom, setPreviewZoom] = useState(100);
  const [previewPanMode, setPreviewPanMode] = useState(false);
  const [previewPan, setPreviewPan] = useState({ x: 0, y: 0 });

  const timerRef = useRef<number | null>(null);
  const analysisTimerRef = useRef<number | null>(null);
  const scanPhotoRefreshRef = useRef(0);
  const busyRef = useRef(false);
  const loadSeqRef = useRef(0);
  const categoryRefreshRef = useRef(new Set<string>());
  const initialAlbumOpenedRef = useRef(false);
  const previewDragRef = useRef<{
    startX: number;
    startY: number;
    originX: number;
    originY: number;
  } | null>(null);

  const stopAnalysisProgress = useCallback(() => {
    if (analysisTimerRef.current !== null) {
      window.clearInterval(analysisTimerRef.current);
      analysisTimerRef.current = null;
    }
  }, []);

  const startAnalysisProgress = useCallback(
    (label: string, totalCount: number) => {
      stopAnalysisProgress();
      const total = Math.min(Math.max(totalCount, 0), MAX_IMPORT_PHOTOS);
      const duration = total <= 1000 ? 30000 : 60000;
      const started = Date.now();
      setAnalysisProgress({ active: true, label, percent: 1, total });
      analysisTimerRef.current = window.setInterval(() => {
        const elapsed = Date.now() - started;
        const next = Math.min(
          95,
          Math.max(1, Math.round((elapsed / duration) * 95)),
        );
        setAnalysisProgress((prev) =>
          prev?.active ? { ...prev, percent: next } : prev,
        );
      }, 300);
    },
    [stopAnalysisProgress],
  );

  const finishAnalysisProgress = useCallback(
    (label?: string) => {
      stopAnalysisProgress();
      setAnalysisProgress((prev) =>
        prev
          ? { ...prev, active: false, label: label || prev.label, percent: 100 }
          : null,
      );
      window.setTimeout(() => {
        setAnalysisProgress((prev) => (prev && !prev.active ? null : prev));
      }, 1400);
    },
    [stopAnalysisProgress],
  );

  useEffect(() => {
    let alive = true;
    const t = window.setInterval(async () => {
      try {
        const i = await window.api.sidecarInfo();
        if (!alive) return;
        setInfo(i);
        if (i.ready) window.clearInterval(t);
      } catch {
        /* 主进程尚未注册 handler，继续等 */
      }
    }, 300);
    return () => {
      alive = false;
      window.clearInterval(t);
    };
  }, []);

  useEffect(() => {
    const prevent = (e: DragEvent): void => e.preventDefault();
    document.addEventListener("dragover", prevent);
    document.addEventListener("drop", prevent);
    return () => {
      document.removeEventListener("dragover", prevent);
      document.removeEventListener("drop", prevent);
    };
  }, []);

  useEffect(() => () => stopAnalysisProgress(), [stopAnalysisProgress]);

  useEffect(() => {
    if (!info?.ready) return;
    window.api
      .listModels()
      .then(setModelsStatus)
      .catch(() => {});
    window.api
      .listAlbums()
      .then((a) => setAlbums(a.albums))
      .catch(() => {});
  }, [info?.ready]);

  const stopPolling = useCallback(() => {
    if (timerRef.current !== null) {
      window.clearInterval(timerRef.current);
      timerRef.current = null;
    }
  }, []);

  const tick = useCallback(
    async (jobId: string, path: string) => {
      if (busyRef.current) return;
      busyRef.current = true;
      try {
        const st = await window.api.scanStatus(jobId);
        setJob(st);
        const now = Date.now();
        if (st.state !== "running" || now - scanPhotoRefreshRef.current >= 3000) {
          scanPhotoRefreshRef.current = now;
          const res = await window.api.listPhotos(path, 0, MAX_IMPORT_PHOTOS, "shot");
          setPhotos(res.photos);
          setCounts(countStatuses(res.photos));
        }
        if (st.state !== "running") {
          stopPolling();
          const all = await window.api.listPhotos(
            path,
            0,
            MAX_IMPORT_PHOTOS,
            "shot",
          );
          setPhotos(all.photos);
          setCounts(countStatuses(all.photos));
          if (st.warning) setError(st.warning);
          if (st.state === "error" && st.error) setError(st.error);
          else if (st.state === "done") {
            void runCluster(path, { label: "导入完成，自动 AI 分析中" });
            window.api
              .listAlbums()
              .then((a) => setAlbums(a.albums))
              .catch(() => {});
          }
        }
      } catch (e) {
        stopPolling();
        setError(e instanceof Error ? e.message : String(e));
      } finally {
        busyRef.current = false;
      }
    },
    [stopPolling],
  );

  const startScan = useCallback(
    async (path: string) => {
      loadSeqRef.current += 1;
      stopPolling();
      setError(null);
      setPhotos([]);
      setJob(null);
      setGroups([]);
      setCluster(null);
      setCounts({});
      setRejectBannerHidden(false);
      setTimeline([]);
      setCompareIds([]);
      setCompareSource("");
      setCompareMode("side");
      setCompareZoom(false);
      setDuel(null);
      setRetouchExportOpen(false);
      setRetouchMask(false);
      setRetouchResultUrl(null);
      setView("project");
      setAlbumNavOpen(true);
      setSelectionNavOpen(false);
      setFilter("all");
      setSelected(null);
      setDetail(null);
      setRoot(path);
      scanPhotoRefreshRef.current = 0;
      try {
        const { job_id } = await window.api.startScan(path);
        window.api
          .listAlbums()
          .then((a) => setAlbums(a.albums))
          .catch(() => {});
        startAnalysisProgress("导入与 AI 分析同步执行中", MAX_IMPORT_PHOTOS);
        timerRef.current = window.setInterval(
          () => void tick(job_id, path),
          1000,
        );
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      }
    },
    [startAnalysisProgress, stopPolling, tick],
  );

  const runCluster = useCallback(
    async (
      path: string,
      options: { progress?: boolean; label?: string } = {},
    ) => {
      const totalForProgress = Math.min(
        Math.max(photos.length, job?.total ?? 0),
        MAX_IMPORT_PHOTOS,
      );
      const showProgress = options.progress !== false;
      if ((photos.length || job?.total_found || 0) > MAX_IMPORT_PHOTOS) {
        setError(
          `单次最多完整分析 ${MAX_IMPORT_PHOTOS.toLocaleString()} 张照片，超过部分请分相薄导入。`,
        );
      }
      if (showProgress)
        startAnalysisProgress(
          options.label || "AI 分析中",
          totalForProgress || 1000,
        );
      setClustering(true);
      try {
        const r = await window.api.runCluster(path);
        setCluster(r);
        setCounts({ pick: r.pick, maybe: r.maybe, reject: r.reject });
        const g = await window.api.listGroups(path);
        setGroups(g.groups);
        const refreshed = await window.api.listPhotos(
          path,
          0,
          MAX_IMPORT_PHOTOS,
          "shot",
        );
        setPhotos(refreshed.photos);
        if (showProgress) finishAnalysisProgress("AI 分析完成");
      } catch (e) {
        stopAnalysisProgress();
        setAnalysisProgress(null);
        setError(e instanceof Error ? e.message : String(e));
      } finally {
        setClustering(false);
      }
    },
    [
      finishAnalysisProgress,
      job?.total,
      job?.total_found,
      photos.length,
      startAnalysisProgress,
      stopAnalysisProgress,
    ],
  );

  // 选中变化时拉取详情
  useEffect(() => {
    if (selected == null) {
      setDetail(null);
      return;
    }
    setDetailCollapsed(false);
    let alive = true;
    window.api
      .getPhotoDetail(selected)
      .then((d) => {
        if (alive) setDetail(d);
      })
      .catch(() => {
        /* 详情拉取失败忽略 */
      });
    return () => {
      alive = false;
    };
  }, [selected]);

  // 扫描完成后刷新相薄列表
  useEffect(() => {
    if (job?.state === "done") {
      window.api
        .listAlbums()
        .then((a) => setAlbums(a.albums))
        .catch(() => {});
    }
  }, [job?.state]);

  useEffect(() => {
    setCounts(countStatuses(photos));
  }, [photos]);

  const applyStatus = useCallback(
    async (ids: number[], status: PhotoStatus) => {
      if (!root || ids.length === 0) return;
      const idSet = new Set(ids);
      setPhotos((prev) =>
        prev.map((p) => (idSet.has(p.id) ? { ...p, status } : p)),
      );
      setDetail((prev) =>
        prev && idSet.has(prev.id) ? { ...prev, status } : prev,
      );
      setGroups((prev) =>
        prev.map((g) => ({
          ...g,
          members: g.members.map((m) =>
            idSet.has(m.id) ? { ...m, status } : m,
          ),
        })),
      );
      try {
        const r = await window.api.setStatus(root, ids, status);
        setCounts(r.counts);
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      }
    },
    [root],
  );

  const toggleStatus = useCallback(
    (id: number, status: Exclude<PhotoStatus, "none">) => {
      const current =
        detail?.id === id
          ? detail.status
          : photos.find((p) => p.id === id)?.status;
      const next =
        current === status
          ? status === "pick"
            ? "maybe"
            : status === "maybe"
              ? "reject"
              : "reject"
          : status;
      void applyStatus([id], next);
    },
    [applyStatus, detail, photos],
  );

  const toggleGroupRecommendation = useCallback(
    (group: GroupDto) => {
      const rep = group.members.find((m) => m.id === group.rep_photo_id);
      void applyStatus(
        [group.rep_photo_id],
        rep?.status === "pick" ? "none" : "pick",
      );
    },
    [applyStatus],
  );

  const toggleGroupReject = useCallback(
    (group: GroupDto) => {
      const ids = group.members.map((m) => m.id);
      const allRejected = group.members.every((m) => m.status === "reject");
      void applyStatus(ids, allRejected ? "none" : "reject");
    },
    [applyStatus],
  );

  const enterCompare = useCallback((ids: number[], source: string) => {
    const unique = Array.from(new Set(ids));
    setCompareIds(unique);
    setCompareSource(source);
    setCompareMode("side");
    setCompareZoom(false);
    setDuel(null);
    setSelected(unique[0] ?? null);
    setView("compare");
  }, []);

  const addToCompare = useCallback((id: number) => {
    setCompareIds((prev) => (prev.includes(id) ? prev : [...prev, id]));
    setCompareSource("手动挑选");
  }, []);

  const comparePhotos = useMemo(
    () =>
      compareIds
        .map((id) => photos.find((p) => p.id === id))
        .filter((p): p is PhotoDto => Boolean(p)),
    [compareIds, photos],
  );

  const startDuel = useCallback(() => {
    const ordered = [...comparePhotos].sort(
      (a, b) => (b.total ?? -1) - (a.total ?? -1),
    );
    const ids = ordered.map((p) => p.id);
    setDuel({
      champ: ids[0] ?? null,
      challenger: ids[1] ?? null,
      queue: ids.slice(2),
      eliminated: [],
      done: ids.length < 2,
      winner: ids[0] ?? null,
    });
  }, [comparePhotos]);

  const switchCompareMode = useCallback(
    (mode: CompareMode) => {
      setCompareMode(mode);
      if (mode === "duel") startDuel();
    },
    [startDuel],
  );

  const pickDuelWinner = useCallback((winner: number) => {
    setDuel((prev) => {
      if (!prev || prev.done) return prev;
      const loser = winner === prev.champ ? prev.challenger : prev.champ;
      const [nextChallenger, ...queue] = prev.queue;
      return {
        champ: winner,
        challenger: nextChallenger ?? null,
        queue,
        eliminated:
          loser == null ? prev.eliminated : [...prev.eliminated, loser],
        done: nextChallenger == null,
        winner: nextChallenger == null ? winner : null,
      };
    });
    setSelected(winner);
  }, []);

  const applyFavorite = useCallback(
    async (id: number, favorite: boolean) => {
      if (!root) return;
      const nextStatus: PhotoStatus = favorite ? "none" : "maybe";
      const nextFavorite = favorite ? 1 : 0;
      const updatePhoto = <T extends PhotoDto | PhotoDetailDto>(p: T): T =>
        ({ ...p, favorite: nextFavorite, status: nextStatus }) as T;
      setPhotos((prev) => prev.map((p) => (p.id === id ? updatePhoto(p) : p)));
      setDetail((prev) => (prev && prev.id === id ? updatePhoto(prev) : prev));
      setGroups((prev) =>
        prev.map((g) => ({
          ...g,
          members: g.members.map((m) =>
            m.id === id ? { ...m, status: nextStatus } : m,
          ),
        })),
      );
      try {
        await window.api.setFavorite([id], favorite);
        const r = await window.api.setStatus(root, [id], nextStatus);
        setCounts(r.counts);
        const a = await window.api.listAlbums();
        setAlbums(a.albums);
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      }
    },
    [root],
  );

  const deletePhotos = useCallback(
    async (ids: number[]) => {
      if (ids.length === 0) return;
      const ok = window.confirm(
        `删除选中的 ${ids.length} 张照片？\n\n照片及其原始文件将被永久删除，无法恢复。`,
      );
      if (!ok) return;
      const idSet = new Set(ids);
      try {
        if (typeof window.api.deletePhotos !== "function") {
          throw new Error("应用需要重启后才能使用照片删除功能");
        }
        await window.api.deletePhotos(ids);
        // 乐观更新：从各处移除被删照片（counts 经 photos 的 effect 自动重算）。
        setPhotos((prev) => prev.filter((p) => !idSet.has(p.id)));
        setCompareIds((prev) => prev.filter((id) => !idSet.has(id)));
        setGroups((prev) =>
          prev
            .map((g) => {
              const members = g.members.filter((m) => !idSet.has(m.id));
              return { ...g, members, size: members.length };
            })
            .filter((g) => g.members.length > 0),
        );
        setSelected((cur) => (cur != null && idSet.has(cur) ? null : cur));
        setDetail((prev) => (prev && idSet.has(prev.id) ? null : prev));
        // 后台对齐相薄张数统计；失败不影响已生效的删除。
        void window.api
          .listAlbums()
          .then((a) => setAlbums(a.albums))
          .catch(() => {});
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      }
    },
    [],
  );

  const runRescore = useCallback(async () => {
    if (!root) return;
    setRescoring(true);
    setError(null);
    try {
      await window.api.rescore(root);
      const refreshed = await window.api.listPhotos(
        root,
        0,
        MAX_IMPORT_PHOTOS,
        "shot",
      );
      setPhotos(refreshed.photos);
      if (selected != null) {
        const d = await window.api.getPhotoDetail(selected);
        setDetail(d);
      }
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setRescoring(false);
    }
  }, [root, selected]);

  const learnPreference = useCallback(async () => {
    if (!root) return;
    setPrefTraining(true);
    if (photos.length > MAX_IMPORT_PHOTOS) {
      setError(
        `单次最多完整分析 ${MAX_IMPORT_PHOTOS.toLocaleString()} 张照片，超过部分请分相薄导入。`,
      );
    }
    startAnalysisProgress(
      "偏好学习前自动 AI 分析中",
      Math.min(photos.length || 1000, MAX_IMPORT_PHOTOS),
    );
    try {
      await window.api.rescore(root);
      await runCluster(root, { progress: false });
      const r = await window.api.trainPreference(root);
      setPrefResult(r);
      if (r.ok) {
        const refreshed = await window.api.listPhotos(
          root,
          0,
          MAX_IMPORT_PHOTOS,
          "shot",
        );
        setPhotos(refreshed.photos);
        setView("all");
        setSortBy("like");
        setPrefActive(true);
      }
      finishAnalysisProgress("偏好学习完成");
    } catch (e) {
      stopAnalysisProgress();
      setAnalysisProgress(null);
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setPrefTraining(false);
    }
  }, [
    finishAnalysisProgress,
    photos.length,
    root,
    runCluster,
    startAnalysisProgress,
    stopAnalysisProgress,
  ]);

  const togglePreference = useCallback(() => {
    if (prefActive) {
      setPrefActive(false);
      setSortBy("total");
    } else if (prefResult?.ok) {
      setPrefActive(true);
      setSortBy("like");
    } else {
      void learnPreference();
    }
  }, [prefActive, prefResult, learnPreference]);

  const exportCurrent = useCallback(async () => {
    const label =
      filter === "pick" ? "精选推荐" : filter === "fav" ? "已收藏" : "";
    if (!label) return;
    const ids = photos.filter((p) => photoMatches(p, filter)).map((p) => p.id);
    if (ids.length === 0) return;
    setExportMsg("导出中…");
    try {
      const r = await window.api.exportPhotos(ids, label);
      setExportMsg(
        `已导出 ${r.exported} 张到照片所在目录的「${label}」子文件夹` +
          (r.skipped
            ? `（${r.skipped} 张因原文件不可用或同名已存在而跳过）`
            : ""),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setExportMsg(null);
    }
  }, [filter, photos]);

  const applyWeights = useCallback(
    async (reset: boolean) => {
      if (!root) return;
      const w = reset
        ? { technical: 35, composition: 30, aesthetic: 20, specialized: 15 }
        : customWeights;
      startAnalysisProgress(
        "自定义权重重算中",
        Math.min(photos.length || 1000, MAX_IMPORT_PHOTOS),
      );
      try {
        await window.api.reweight({
          root,
          technical: w.technical,
          composition: w.composition,
          aesthetic: w.aesthetic,
          specialized: w.specialized,
          reset,
        });
        const refreshed = await window.api.listPhotos(
          root,
          0,
          MAX_IMPORT_PHOTOS,
          "shot",
        );
        setPhotos(refreshed.photos);
        if (selected != null) {
          const d = await window.api.getPhotoDetail(selected);
          setDetail(d);
        }
        setWeightMode(reset ? "default" : "custom");
        setShowWeightModal(false);
        finishAnalysisProgress("权重重算完成");
      } catch (e) {
        stopAnalysisProgress();
        setAnalysisProgress(null);
        setError(e instanceof Error ? e.message : String(e));
      }
    },
    [
      customWeights,
      finishAnalysisProgress,
      photos.length,
      root,
      selected,
      startAnalysisProgress,
      stopAnalysisProgress,
    ],
  );

  const openScoringRules = useCallback(async () => {
    setShowScoringModal(true);
    try {
      setScoringRules(await window.api.getScoringRules());
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  const saveScoringRules = useCallback(
    async (rules: ScoringRules) => {
      startAnalysisProgress(
        "评分规则重算中",
        Math.min(photos.length || 1000, MAX_IMPORT_PHOTOS),
      );
      try {
        const res = await window.api.saveScoringRules(root ?? "", rules);
        setScoringRules(res);
        if (root) {
          const refreshed = await window.api.listPhotos(
            root,
            0,
            MAX_IMPORT_PHOTOS,
            "shot",
          );
          setPhotos(refreshed.photos);
          if (selected != null) {
            setDetail(await window.api.getPhotoDetail(selected));
          }
        }
        setShowScoringModal(false);
        finishAnalysisProgress("评分规则已生效");
      } catch (e) {
        stopAnalysisProgress();
        setAnalysisProgress(null);
        setError(e instanceof Error ? e.message : String(e));
      }
    },
    [
      finishAnalysisProgress,
      photos.length,
      root,
      selected,
      startAnalysisProgress,
      stopAnalysisProgress,
    ],
  );

  const toggleDeepModels = useCallback(async () => {
    const next = !modelsStatus?.deep_enabled;
    if (next) {
      setDeepModelBusy(true);
      setError(null);
      try {
        const cfg: ModelConfigDto = await window.api.getModelConfig();
        setDeepConfigDraft(cfg.weights);
        setDeepConfigModels(cfg.models);
        setDeepConfigOpen(true);
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      } finally {
        setDeepModelBusy(false);
      }
      return;
    }
    setDeepModelBusy(true);
    startAnalysisProgress(
      "切换 CPU 纯算法并自动 AI 分析中",
      Math.min(photos.length || 1000, MAX_IMPORT_PHOTOS),
    );
    try {
      const r: DeepModelResult = await window.api.setDeepModels(next);
      setModelsStatus({
        models: r.models,
        ready: r.ready,
        total: r.total,
        engine: r.engine,
        deep_enabled: r.enabled,
        gpu: r.gpu,
        model_weights: r.model_weights,
        weight_total: r.weight_total,
      });
      if (!r.ok) {
        const detail = r.gpu?.notes?.[0] ? `：${r.gpu.notes[0]}` : "";
        setError(`${r.reason || "当前电脑不支持 GPU 深度模型模式"}${detail}`);
      } else if (!r.enabled && root) {
        await window.api.rescore(root);
        await runCluster(root, { progress: false });
        if (selected != null) {
          const d = await window.api.getPhotoDetail(selected);
          setDetail(d);
        }
        finishAnalysisProgress("CPU 纯算法评分已应用");
      }
      window.api
        .listModels()
        .then(setModelsStatus)
        .catch(() => {});
    } catch (e) {
      stopAnalysisProgress();
      setAnalysisProgress(null);
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setDeepModelBusy(false);
    }
  }, [
    finishAnalysisProgress,
    modelsStatus?.deep_enabled,
    photos.length,
    root,
    runCluster,
    selected,
    startAnalysisProgress,
    stopAnalysisProgress,
  ]);

  const deepWeightTotal = useMemo(
    () =>
      Object.values(deepConfigDraft).reduce(
        (sum, v) => sum + (Number(v) || 0),
        0,
      ),
    [deepConfigDraft],
  );

  const updateDeepWeight = useCallback((name: string, value: number) => {
    setDeepConfigDraft((prev) => ({
      ...prev,
      [name]: Math.max(0, Math.min(100, value)),
    }));
  }, []);

  const confirmDeepConfig = useCallback(async () => {
    if (deepWeightTotal !== 100) {
      setError(`深度模型总权重必须等于 100%，当前为 ${deepWeightTotal}%`);
      return;
    }
    setDeepModelBusy(true);
    setError(null);
    try {
      await window.api.saveModelConfig(deepConfigDraft);
      const r: DeepModelResult = await window.api.setDeepModels(true);
      setModelsStatus({
        models: r.models,
        ready: r.ready,
        total: r.total,
        engine: r.engine,
        deep_enabled: r.enabled,
        gpu: r.gpu,
        model_weights: r.model_weights,
        weight_total: r.weight_total,
      });
      setDeepConfigOpen(false);
      window.api
        .listModels()
        .then(setModelsStatus)
        .catch(() => {});
      if (!r.ok) {
        const detail = r.gpu?.notes?.[0] ? `：${r.gpu.notes[0]}` : "";
        setError(`${r.reason || "当前电脑不支持 GPU 深度模型模式"}${detail}`);
      } else if (r.enabled && root) {
        startAnalysisProgress(
          "深度模型推理中",
          Math.min(photos.length || 1000, MAX_IMPORT_PHOTOS),
        );
        await window.api.rescore(root);
        await runCluster(root, { progress: false });
        if (selected != null) {
          const d = await window.api.getPhotoDetail(selected);
          setDetail(d);
        }
        const refreshedModels = await window.api.listModels();
        setModelsStatus(refreshedModels);
        finishAnalysisProgress("深度模型推理完成");
      }
    } catch (e) {
      stopAnalysisProgress();
      setAnalysisProgress(null);
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setDeepModelBusy(false);
    }
  }, [
    deepConfigDraft,
    deepWeightTotal,
    finishAnalysisProgress,
    photos.length,
    root,
    runCluster,
    selected,
    startAnalysisProgress,
    stopAnalysisProgress,
  ]);

  // 选用模型包：未下载的 Pro 先下载，再切换，最后按所选包重新推理（rescore）
  const selectPack = useCallback(
    async (pack: string) => {
      if (modelsStatus?.active_pack === pack || packBusy != null) return;
      setPackBusy(pack);
      setError(null);
      try {
        let r = await window.api.selectModelPack(pack);
        // Pro 增强版需 GPU：不支持 GPU 时后端禁止切换/下载，直接提示，不再尝试下载。
        if (!r.ok && r.gpu_unsupported) {
          const detail = r.gpu?.notes?.[0] ? `：${r.gpu.notes[0]}` : "";
          setError(
            `${r.reason || "当前电脑不支持 GPU，无法启用 Pro 增强版"}${detail}`,
          );
          return;
        }
        if (!r.ok && r.needs_download) {
          startAnalysisProgress(
            "下载 Pro 增强模型包中",
            Math.min(photos.length || 1000, MAX_IMPORT_PHOTOS),
          );
          const dl = await window.api.downloadModelPack(pack);
          if (!dl.ok && dl.gpu_unsupported) {
            stopAnalysisProgress();
            setAnalysisProgress(null);
            const detail = dl.gpu?.notes?.[0] ? `：${dl.gpu.notes[0]}` : "";
            setError(
              `${dl.reason || "当前电脑不支持 GPU，无法下载 Pro 增强版"}${detail}`,
            );
            return;
          }
          r = await window.api.selectModelPack(pack);
        }
        if (!r.ok) {
          stopAnalysisProgress();
          setAnalysisProgress(null);
          setError(r.reason || "切换模型包失败");
          return;
        }
        const ms = await window.api.listModels();
        setModelsStatus(ms);
        if (modelsStatus?.deep_enabled && root) {
          startAnalysisProgress(
            `按${pack === "pro" ? "Pro 增强" : "基础"}包重新推理中`,
            Math.min(photos.length || 1000, MAX_IMPORT_PHOTOS),
          );
          await window.api.rescore(root);
          const refreshed = await window.api.listPhotos(
            root,
            0,
            MAX_IMPORT_PHOTOS,
            "shot",
          );
          setPhotos(refreshed.photos);
          setCounts(countStatuses(refreshed.photos));
          if (selected != null) {
            const d = await window.api.getPhotoDetail(selected);
            setDetail(d);
          }
          finishAnalysisProgress(
            `已切换到${pack === "pro" ? "Pro 增强版" : "基础版"}并重新推理`,
          );
        }
      } catch (e) {
        stopAnalysisProgress();
        setAnalysisProgress(null);
        setError(e instanceof Error ? e.message : String(e));
      } finally {
        setPackBusy(null);
      }
    },
    [
      modelsStatus?.active_pack,
      modelsStatus?.deep_enabled,
      packBusy,
      photos.length,
      root,
      selected,
      startAnalysisProgress,
      finishAnalysisProgress,
      stopAnalysisProgress,
    ],
  );

  const runModuleAnalysis = useCallback(
    async (key: string, includeGroups = false) => {
      if (!root) return;
      setReanalyzingKey(key);
      startAnalysisProgress(
        "AI 二次分析中",
        Math.min(photos.length || 1000, MAX_IMPORT_PHOTOS),
      );
      try {
        if (typeof window.api.rebuildCategories === "function") {
          await window.api.rebuildCategories(root);
        }
        await window.api.rescore(root);
        if (includeGroups) {
          await runCluster(root, { progress: false });
        } else {
          const refreshed = await window.api.listPhotos(
            root,
            0,
            MAX_IMPORT_PHOTOS,
            "shot",
          );
          setPhotos(refreshed.photos);
          setCounts(countStatuses(refreshed.photos));
        }
        if (selected != null) {
          const d = await window.api.getPhotoDetail(selected);
          setDetail(d);
        }
        finishAnalysisProgress("AI 二次分析完成");
      } catch (e) {
        stopAnalysisProgress();
        setAnalysisProgress(null);
        setError(e instanceof Error ? e.message : String(e));
      } finally {
        setReanalyzingKey(null);
      }
    },
    [
      finishAnalysisProgress,
      photos.length,
      root,
      runCluster,
      selected,
      startAnalysisProgress,
      stopAnalysisProgress,
    ],
  );

  const loadAlbum = useCallback(async (album: AlbumDto) => {
    const seq = ++loadSeqRef.current;
    setRoot(album.path);
    setView("project");
    setAlbumNavOpen(true);
    setSelectionNavOpen(false);
    setFilter("all");
    setGroups([]);
    setCluster(null);
    setCounts({});
    setRejectBannerHidden(false);
    setTimeline([]);
    setCompareIds([]);
    setCompareSource("");
    setCompareMode("side");
    setCompareZoom(false);
    setDuel(null);
    setRetouchExportOpen(false);
    setRetouchMask(false);
    setRetouchResultUrl(null);
    setSelected(null);
    setDetail(null);
    try {
      const res = await window.api.listPhotos(
        album.path,
        0,
        MAX_IMPORT_PHOTOS,
        "shot",
      );
      if (seq !== loadSeqRef.current) return;
      setPhotos(res.photos);
      setCounts(countStatuses(res.photos));
      setSelected(null);

      if (
        typeof window.api.rebuildCategories === "function" &&
        !categoryRefreshRef.current.has(album.path)
      ) {
        categoryRefreshRef.current.add(album.path);
        void window.api
          .rebuildCategories(album.path)
          .then(async () => {
            const refreshed = await window.api.listPhotos(
              album.path,
              0,
              MAX_IMPORT_PHOTOS,
              "shot",
            );
            if (seq !== loadSeqRef.current) return;
            setPhotos(refreshed.photos);
            setCounts(countStatuses(refreshed.photos));
            setSelected((current) =>
              current != null &&
              refreshed.photos.some((photo) => photo.id === current)
                ? current
                : (refreshed.photos[0]?.id ?? null),
            );
          })
          .catch(() => {
            categoryRefreshRef.current.delete(album.path);
            /* 主题分类后台刷新失败不阻塞相薄切换 */
          });
      }
    } catch (e) {
      if (seq === loadSeqRef.current)
        setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  // 首次进入应用时默认打开相薄列表中的第一项，并展示该相薄第一张照片。
  useEffect(() => {
    if (
      !info?.ready ||
      root ||
      initialAlbumOpenedRef.current ||
      albums.length === 0
    )
      return;
    initialAlbumOpenedRef.current = true;
    void loadAlbum(albums[0]);
  }, [albums, info?.ready, loadAlbum, root]);

  const deleteAlbum = useCallback(
    async (album: AlbumDto) => {
      const ok = window.confirm(
        `从像素领航员中删除相薄「${album.name}」？\n\n原始照片不会被删除。`,
      );
      if (!ok) return;
      try {
        if (typeof window.api.deleteAlbum !== "function") {
          throw new Error("应用需要重启后才能使用相薄删除功能");
        }
        const r = await window.api.deleteAlbum(album.id);
        // 乐观更新：删除已在引擎落库，立即从列表移除，避免后续 listAlbums 因引擎被
        // 长任务（分类重建/聚类/重评分共享单一 DB 锁）阻塞或失败时相薄残留在侧栏。
        const deletedIndex = albums.findIndex((a) => a.id === album.id);
        const remaining = albums.filter((a) => a.id !== album.id);
        setAlbums(remaining);
        if (root === r.path) {
          const fallback =
            remaining.length > 0
              ? remaining[deletedIndex >= 0 ? deletedIndex % remaining.length : 0]
              : null;
          if (fallback) {
            void loadAlbum(fallback);
          } else {
            loadSeqRef.current += 1;
            setRoot(null);
            setPhotos([]);
            setJob(null);
            setGroups([]);
            setCluster(null);
            setCounts({});
            setTimeline([]);
            setCompareIds([]);
            setCompareSource("");
            setCompareMode("side");
            setCompareZoom(false);
            setDuel(null);
            setRetouchExportOpen(false);
            setRetouchMask(false);
            setRetouchResultUrl(null);
            setSelected(null);
            setDetail(null);
            setView("project");
          }
        }
        // 后台对齐其余相薄的张数等统计；失败也不影响已生效的删除。
        void window.api
          .listAlbums()
          .then((next) => setAlbums(next.albums))
          .catch(() => {});
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      }
    },
    [albums, loadAlbum, root],
  );

  const openGroups = useCallback(() => {
    setView("groups");
    if (root && cluster === null && !clustering) void runCluster(root);
  }, [root, cluster, clustering, runCluster]);

  const loadTimeline = useCallback(
    async (gap: number) => {
      if (!root) return;
      try {
        const t = await window.api.listTimeline(root, gap);
        setTimeline(t.segments);
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      }
    },
    [root],
  );

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragging(false);
      if (!info?.ready) return;
      const f = e.dataTransfer.files[0];
      if (!f) return;
      const p = window.api.getPathForFile(f);
      if (p) void startScan(p);
    },
    [info, startScan],
  );

  const pick = useCallback(async () => {
    const p = await window.api.pickFolder();
    if (p) void startScan(p);
  }, [startScan]);

  const filteredPhotos = useMemo(() => {
    let list = photos;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      list = list.filter((p) => p.filename.toLowerCase().includes(q));
    }
    if (filter !== "all") list = list.filter((p) => photoMatches(p, filter));
    const sorted = [...list];
    if (sortBy === "like")
      sorted.sort((a, b) => (b.like_prob ?? -1) - (a.like_prob ?? -1));
    else if (sortBy === "total")
      sorted.sort((a, b) => (b.total ?? -1) - (a.total ?? -1));
    else
      sorted.sort((a, b) => (a.shot_at ?? "").localeCompare(b.shot_at ?? ""));
    return sorted;
  }, [photos, search, filter, sortBy]);

  const filteredAlbums = useMemo(() => {
    if (!search.trim()) return albums;
    const q = search.trim().toLowerCase();
    return albums.filter(
      (a) =>
        a.name.toLowerCase().includes(q) || a.path.toLowerCase().includes(q),
    );
  }, [albums, search]);

  const projectPhotos = useMemo(() => {
    let list = photos;
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      list = list.filter((p) => p.filename.toLowerCase().includes(q));
    }
    return [...list].sort((a, b) =>
      (a.shot_at ?? "").localeCompare(b.shot_at ?? ""),
    );
  }, [photos, search]);

  const retouchSidebarPhotos = useMemo(() => {
    const list = projectPhotos;
    if (retouchFilter === "pick")
      return list.filter((p) => p.status === "pick");
    if (retouchFilter === "fav") return list.filter((p) => Boolean(p.favorite));
    return list.filter((p) => p.status === "pick" || Boolean(p.favorite));
  }, [projectPhotos, retouchFilter]);

  const categoryCounts = useMemo(
    () =>
      SMART_CATEGORIES.map((category) => ({
        category,
        count: photos.filter((p) => p.category === category).length,
      })),
    [photos],
  );


  const problemCounts = useMemo(
    () =>
      PROBLEM_GROUPS.map((group) => ({
        ...group,
        count: photos.filter((p) => photoMatches(p, `q:${group.key}`)).length,
      })),
    [photos],
  );

  const navList = useMemo(
    () =>
      view === "project"
        ? projectPhotos.map((p) => p.id)
        : view === "all"
          ? filteredPhotos.map((p) => p.id)
          : view === "timeline"
            ? timeline.flatMap((s) => s.members.map((m) => m.id))
            : view === "compare"
              ? compareIds
              : view === "retouch"
                ? filteredPhotos.map((p) => p.id)
                : groups.flatMap((g) => g.members.map((m) => m.id)),
    [view, projectPhotos, filteredPhotos, groups, timeline, compareIds],
  );

  const movePreview = useCallback(
    (direction: -1 | 1) => {
      if (previewId == null || navList.length === 0) return;
      const current = navList.indexOf(previewId);
      const base = current >= 0 ? current : 0;
      const next = (base + direction + navList.length) % navList.length;
      const nextId = navList[next];
      setPreviewId(nextId);
      setSelected(nextId);
      setPreviewPan({ x: 0, y: 0 });
    },
    [navList, previewId],
  );

  const closePreview = useCallback(() => {
    setPreviewId(null);
    setPreviewZoom(100);
    setPreviewPanMode(false);
    setPreviewPan({ x: 0, y: 0 });
  }, []);

  const openPreview = useCallback((id: number) => {
    setPreviewId(id);
    setSelected(id);
    setPreviewZoom(100);
    setPreviewPanMode(false);
    setPreviewPan({ x: 0, y: 0 });
  }, []);

  useEffect(() => {
    const onKey = (e: KeyboardEvent): void => {
      if (e.target instanceof HTMLInputElement) return;
      if (view === "editor") return;
      if (e.key === "Escape" && previewId != null) {
        e.preventDefault();
        closePreview();
        return;
      }
      const k = e.key.toLowerCase();
      if (previewId != null && (k === "arrowright" || k === "arrowleft")) {
        e.preventDefault();
        movePreview(k === "arrowright" ? 1 : -1);
        return;
      }
      if (selected != null && (k === "p" || k === "x" || k === "u")) {
        e.preventDefault();
        toggleStatus(
          selected,
          k === "p" ? "pick" : k === "x" ? "reject" : "maybe",
        );
      } else if (k === "arrowright" || k === "arrowleft") {
        if (navList.length === 0) return;
        e.preventDefault();
        const i = selected == null ? -1 : navList.indexOf(selected);
        const ni =
          k === "arrowright"
            ? Math.min(navList.length - 1, i + 1)
            : Math.max(0, i < 0 ? 0 : i - 1);
        setSelected(navList[ni]);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [
    selected,
    navList,
    toggleStatus,
    previewId,
    movePreview,
    closePreview,
    view,
  ]);

  const rejectStats = useMemo(() => {
    let blur = 0;
    let expo = 0;
    for (const p of photos) {
      if (p.status !== "reject") continue;
      if ((p.sharpness ?? 100) < 20) blur++;
      else if ((p.exposure ?? 100) < 40) expo++;
    }
    return { blur, expo, total: counts.reject ?? 0 };
  }, [photos, counts]);

  const ready = Boolean(info?.ready);
  const port = info?.port ?? 0;
  const pct =
    job && job.total > 0 ? Math.round((job.done / job.total) * 100) : 0;
  const scanning = job?.state === "running";
  const scanned = job?.state === "done";
  const aiAnalyzing = Boolean(analysisProgress);
  const total = photos.length;
  const analyzedTotal = photos.filter((p) => p.total != null).length;
  const favoriteTotal = photos.filter((p) => Boolean(p.favorite)).length;
  const previewPhoto =
    previewId == null ? null : (photos.find((p) => p.id === previewId) ?? null);
  const hasProject = Boolean(root);
  const repOf = (id: number): boolean =>
    detail?.group?.rep_photo_id === id && detail?.group != null;
  const retouchPhoto = useMemo(
    () =>
      (selected == null ? null : photos.find((p) => p.id === selected)) ??
      filteredPhotos[0] ??
      projectPhotos[0] ??
      null,
    [filteredPhotos, photos, projectPhotos, selected],
  );
  const retouchSyncCount = useMemo(() => {
    if (!retouchPhoto) return 0;
    const group = groups.find((g) =>
      g.members.some((m) => m.id === retouchPhoto.id),
    );
    if (group) return Math.max(0, group.size - 1);
    return Math.min(
      18,
      Math.max(
        0,
        photos.filter((p) => p.id !== retouchPhoto.id && p.status !== "reject")
          .length,
      ),
    );
  }, [groups, photos, retouchPhoto]);
  const retouchStrength = useMemo(() => {
    const values = RETOUCH_CONTROLS[retouchModule].map(
      (item) => retouchValues[item.key] ?? item.value,
    );
    return Math.round(
      values.reduce((sum, value) => sum + value, 0) / values.length,
    );
  }, [retouchModule, retouchValues]);
  const showRetouchToast = useCallback((message: string) => {
    setRetouchToast(message);
    window.setTimeout(
      () =>
        setRetouchToast((current) => (current === message ? null : current)),
      1600,
    );
  }, []);
  const runRetouch = useCallback(
    async (message = "AI 修图预览已生成", recipeOverride?: RetouchRecipe) => {
      if (!retouchPhoto) {
        showRetouchToast("请先选择一张照片");
        return;
      }
      setRetouchBusy(true);
      setError(null);
      try {
        const result = await window.api.retouchPhoto({
          photo_id: retouchPhoto.id,
          recipe: recipeOverride ?? retouchRecipe,
          values: retouchValues,
          prompt: retouchPrompt,
        });
        setRetouchResultUrl(`http://127.0.0.1:${port}${result.url}`);
        setRetouchSplit(58);
        showRetouchToast(message);
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      } finally {
        setRetouchBusy(false);
      }
    },
    [
      port,
      retouchPhoto,
      retouchPrompt,
      retouchRecipe,
      retouchValues,
      showRetouchToast,
    ],
  );

  useEffect(() => {
    setRetouchResultUrl(null);
  }, [retouchPhoto?.id]);

  // ---- 主界面：项目优先的四区布局 ----

  return {
    info,
    root,
    photos,
    job,
    error,
    setError,
    dragging,
    setDragging,
    view,
    setView,
    albumNavOpen,
    setAlbumNavOpen,
    selectionNavOpen,
    setSelectionNavOpen,
    selectionOverviewOpen,
    setSelectionOverviewOpen,
    smartCategoryOpen,
    setSmartCategoryOpen,
    problemNavOpen,
    setProblemNavOpen,
    filter,
    setFilter,
    sortBy,
    setSortBy,
    gridColumns,
    setGridColumns,
    search,
    setSearch,
    groups,
    cluster,
    clustering,
    counts,
    timeline,
    timelineGap,
    setTimelineGap,
    compareIds,
    compareSource,
    compareMode,
    compareZoom,
    setCompareZoom,
    compareColumns,
    setCompareColumns,
    detailCollapsed,
    setDetailCollapsed,
    duel,
    retouchRecipe,
    setRetouchRecipe,
    retouchModule,
    setRetouchModule,
    retouchValues,
    setRetouchValues,
    retouchSplit,
    setRetouchSplit,
    retouchMask,
    setRetouchMask,
    retouchPrompt,
    setRetouchPrompt,
    retouchExportOpen,
    setRetouchExportOpen,
    retouchExportPreset,
    setRetouchExportPreset,
    retouchToast,
    retouchBusy,
    setRetouchBusy,
    retouchResultUrl,
    setRetouchResultUrl,
    retouchFilter,
    setRetouchFilter,
    selected,
    setSelected,
    detail,
    rescoring,
    modelsStatus,
    deepModelBusy,
    deepConfigOpen,
    setDeepConfigOpen,
    deepConfigDraft,
    deepConfigModels,
    packBusy,
    prefResult,
    setPrefResult,
    prefTraining,
    prefActive,
    rejectBannerHidden,
    setRejectBannerHidden,
    exportMsg,
    setExportMsg,
    weightMode,
    showWeightModal,
    setShowWeightModal,
    customWeights,
    setCustomWeights,
    showScoringModal,
    setShowScoringModal,
    scoringRules,
    openScoringRules,
    saveScoringRules,
    reanalyzingKey,
    analysisProgress,
    previewZoom,
    setPreviewZoom,
    previewPanMode,
    setPreviewPanMode,
    previewPan,
    setPreviewPan,
    previewDragRef,
    toggleStatus,
    toggleGroupRecommendation,
    toggleGroupReject,
    enterCompare,
    addToCompare,
    comparePhotos,
    startDuel,
    switchCompareMode,
    pickDuelWinner,
    applyFavorite,
    deletePhotos,
    runRescore,
    togglePreference,
    exportCurrent,
    applyWeights,
    toggleDeepModels,
    deepWeightTotal,
    updateDeepWeight,
    confirmDeepConfig,
    selectPack,
    runModuleAnalysis,
    loadAlbum,
    deleteAlbum,
    openGroups,
    loadTimeline,
    onDrop,
    pick,
    filteredPhotos,
    filteredAlbums,
    projectPhotos,
    retouchSidebarPhotos,
    categoryCounts,
    problemCounts,
    movePreview,
    closePreview,
    openPreview,
    rejectStats,
    ready,
    port,
    pct,
    scanning,
    scanned,
    aiAnalyzing,
    total,
    analyzedTotal,
    favoriteTotal,
    previewPhoto,
    hasProject,
    repOf,
    retouchPhoto,
    retouchSyncCount,
    retouchStrength,
    showRetouchToast,
    runRetouch,
  };
}
