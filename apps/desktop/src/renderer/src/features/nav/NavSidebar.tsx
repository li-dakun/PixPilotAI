// NavSidebar（nav 切片）。从 AppShell 抽出，消费 AppStore。
import { useState } from "react";
import { CATEGORY_COLOR, railLogoUrl } from "../../shared/constants";
import { basename, fmtDate } from "../../shared/format";
import { NavItem } from "../../shared/components/NavItem";
import { AlbumNavItem } from "../../shared/components/AlbumNavItem";
import {
  AlbumIcon,
  SelectionIcon,
  PresetIcon,
  SettingsIcon,
  OverviewNavIcon,
  CategoryNavIcon,
  ProblemNavIcon,
  DownBoldIcon,
  UpBoldIcon,
} from "../../shared/components/icons";
import { RetouchSideItem } from "../retouch/RetouchSideItem";
import { useAppStore } from "../../app/store";
import { primaryNavigationForView } from "./primaryNavigation";

const SHOW_PROBLEM_NAV = false;

export function NavSidebar(): React.JSX.Element {
  const {
    root,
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
    search,
    setSearch,
    cluster,
    counts,
    setRetouchResultUrl,
    retouchFilter,
    setRetouchFilter,
    selected,
    setSelected,
    reanalyzingKey,
    runModuleAnalysis,
    loadAlbum,
    deleteAlbum,
    openGroups,
    pick,
    filteredPhotos,
    filteredAlbums,
    projectPhotos,
    retouchSidebarPhotos,
    categoryCounts,
    problemCounts,
    openPreview,
    ready,
    port,
    scanning,
    total,
    favoriteTotal,
    hasProject,
    openScoringRules,
    setShowWeightModal,
  } = useAppStore();
  const primaryNavigation = primaryNavigationForView(view);
  // 设置悬浮框：点击设置后展开「评分规则 / 权重」两项。
  const [settingsMenuOpen, setSettingsMenuOpen] = useState(false);

  return (
    <>
      <aside className="app-rail">
        <img className="rail-logo" src={railLogoUrl} alt="像素领航员" />
        <button
          className={primaryNavigation === "albums" ? "active" : ""}
          title="相薄概览"
          onClick={() => {
            setAlbumNavOpen(true);
            setSelectionNavOpen(false);
            setView("project");
            setFilter("all");
            if (!root && filteredAlbums[0]) {
              void loadAlbum(filteredAlbums[0]);
            } else if (selected == null && projectPhotos[0]) {
              setSelected(projectPhotos[0].id);
            }
          }}
        >
          <AlbumIcon />
        </button>
        <button
          className={primaryNavigation === "selection" ? "active" : ""}
          title="选片"
          disabled={!hasProject}
          onClick={() => {
            setSelectionNavOpen(true);
            setAlbumNavOpen(false);
            if (hasProject) {
              setView("all");
              setFilter("all");
              if (selected == null && (filteredPhotos[0] ?? projectPhotos[0])) {
                setSelected((filteredPhotos[0] ?? projectPhotos[0]).id);
              }
            }
          }}
        >
          <SelectionIcon />
        </button>
        <button
          className={primaryNavigation === "editor" ? "active" : ""}
          title="AI 修图"
          disabled={!hasProject}
          onClick={() => {
            if (selected == null && (filteredPhotos[0] ?? projectPhotos[0])) {
              setSelected((filteredPhotos[0] ?? projectPhotos[0]).id);
            }
            setAlbumNavOpen(false);
            setSelectionNavOpen(false);
            setView("editor");
          }}
        >
          ✦
        </button>
        <button
          className={primaryNavigation === "presets" ? "active" : ""}
          title="滤镜预设"
          disabled={!hasProject}
          onClick={() => {
            if (selected == null && (filteredPhotos[0] ?? projectPhotos[0])) {
              setSelected((filteredPhotos[0] ?? projectPhotos[0]).id);
            }
            setAlbumNavOpen(false);
            setSelectionNavOpen(false);
            setView("presets");
          }}
        >
          <PresetIcon />
        </button>
        <span className="rail-spacer" />
        <div className="rail-settings-wrap">
          <button
            className={`rail-settings ${settingsMenuOpen ? "active" : ""}`}
            title="设置"
            onClick={() => setSettingsMenuOpen((v) => !v)}
          >
            <SettingsIcon />
          </button>
          {settingsMenuOpen && (
            <>
              <div
                className="settings-pop-backdrop"
                onClick={() => setSettingsMenuOpen(false)}
              />
              <div className="settings-pop" role="menu">
                <div className="settings-pop-title">设置</div>
                <button
                  className="settings-pop-item"
                  onClick={() => {
                    setSettingsMenuOpen(false);
                    void openScoringRules();
                  }}
                >
                  评分规则
                </button>
                <button
                  className="settings-pop-item"
                  onClick={() => {
                    setSettingsMenuOpen(false);
                    setShowWeightModal(true);
                  }}
                >
                  权重
                </button>
              </div>
            </>
          )}
        </div>
      </aside>

      {/* 左导航（编辑器视图下隐藏：缩略图列由编辑器自带，作为左侧二级区域） */}
      {view !== "editor" && view !== "presets" && (
        <nav className="sidebar">
          {view === "retouch" ? (
            <div className="retouch-side">
              <div className="sidebar-tools retouch-side-tools">
                <input
                  className="search"
                  placeholder="搜索"
                  value={search}
                  disabled={!ready}
                  onChange={(e) => setSearch(e.target.value)}
                />
                <button
                  className="album-add"
                  title="导入到相薄文件"
                  onClick={() => void pick()}
                  disabled={scanning || !ready}
                >
                  ＋
                </button>
              </div>
              <div className="retouch-side-head">
                <b>{root ? basename(root) : "AI 修图"}</b>
                <span>
                  精选 {(counts.pick ?? 0).toLocaleString()} 张 · 已收藏{" "}
                  {favoriteTotal.toLocaleString()} 张
                </span>
              </div>
              <div className="retouch-side-tabs">
                <button
                  className={retouchFilter === "all" ? "on" : ""}
                  onClick={() => setRetouchFilter("all")}
                >
                  全部
                </button>
                <button
                  className={retouchFilter === "pick" ? "on" : ""}
                  onClick={() => setRetouchFilter("pick")}
                >
                  精选推荐
                </button>
                <button
                  className={retouchFilter === "fav" ? "on" : ""}
                  onClick={() => setRetouchFilter("fav")}
                >
                  已收藏
                </button>
              </div>
              <div className="retouch-side-list">
                {!hasProject ? (
                  <div className="retouch-side-empty">
                    <span>导入相薄后显示待修图照片</span>
                    <button
                      className="btn xs pri"
                      onClick={() => void pick()}
                      disabled={!ready}
                    >
                      导入相薄
                    </button>
                  </div>
                ) : retouchSidebarPhotos.length === 0 ? (
                  <div className="retouch-side-empty">当前筛选下暂无照片</div>
                ) : (
                  retouchSidebarPhotos.map((p) => (
                    <RetouchSideItem
                      key={p.id}
                      photo={p}
                      port={port}
                      active={selected === p.id}
                      onSelect={() => {
                        setSelected(p.id);
                        setRetouchResultUrl(null);
                      }}
                      onPreview={() => openPreview(p.id)}
                    />
                  ))
                )}
              </div>
            </div>
          ) : (
            <>
              <div className="sidebar-tools">
                <input
                  className="search"
                  placeholder="搜索"
                  value={search}
                  disabled={!ready}
                  onChange={(e) => setSearch(e.target.value)}
                />
                <button
                  className="album-add"
                  title="导入到相薄文件"
                  onClick={() => void pick()}
                  disabled={scanning || !ready}
                >
                  ＋
                </button>
              </div>
              {albumNavOpen && (
                <>
                  {filteredAlbums.length === 0 ? (
                    <div className="nav-empty">导入后按文件夹归档</div>
                  ) : (
                    filteredAlbums.map((a) => (
                      <AlbumNavItem
                        key={a.id}
                        color="#8a8a92"
                        label={`${a.name}-${fmtDate(a.created_at)}`}
                        count={a.photo_count}
                        active={root === a.path}
                        onClick={() => void loadAlbum(a)}
                        analyzing={reanalyzingKey === `album:${a.id}`}
                        onAnalyze={() =>
                          void runModuleAnalysis(
                            `album:${a.id}`,
                            view === "groups",
                          )
                        }
                        onDelete={() => void deleteAlbum(a)}
                      />
                    ))
                  )}
                </>
              )}

              {selectionNavOpen && (
                <>
                  <button
                    className="nav-sub nav-tree"
                    onClick={() => setSelectionOverviewOpen((v) => !v)}
                  >
                    <OverviewNavIcon />
                    <b>概览</b>
                    <span className="fold">
                      {selectionOverviewOpen ? (
                        <UpBoldIcon />
                      ) : (
                        <DownBoldIcon />
                      )}
                    </span>
                    <em>{total.toLocaleString()}</em>
                  </button>
                  {selectionOverviewOpen && (
                    <div className="nav-children">
                      <NavItem
                        color="#4fae8d"
                        label="精选推荐"
                        count={counts.pick}
                        active={view === "all" && filter === "pick"}
                        analyzing={reanalyzingKey === "pick"}
                        onAnalyze={
                          hasProject
                            ? () => void runModuleAnalysis("pick")
                            : undefined
                        }
                        onClick={() => {
                          setView("all");
                          setFilter("pick");
                        }}
                      />
                      <NavItem
                        color="#d8b45a"
                        label="待定"
                        count={counts.maybe}
                        active={view === "all" && filter === "maybe"}
                        analyzing={reanalyzingKey === "maybe"}
                        onAnalyze={
                          hasProject
                            ? () => void runModuleAnalysis("maybe")
                            : undefined
                        }
                        onClick={() => {
                          setView("all");
                          setFilter("maybe");
                        }}
                      />
                      <NavItem
                        color="#e0738f"
                        label="已收藏"
                        count={favoriteTotal}
                        active={view === "all" && filter === "fav"}
                        analyzing={reanalyzingKey === "fav"}
                        onAnalyze={
                          hasProject
                            ? () => void runModuleAnalysis("fav")
                            : undefined
                        }
                        onClick={() => {
                          setView("all");
                          setFilter("fav");
                        }}
                      />
                      <NavItem
                        color="#c96a6a"
                        label="已淘汰"
                        count={counts.reject}
                        active={view === "all" && filter === "reject"}
                        analyzing={reanalyzingKey === "reject"}
                        onAnalyze={
                          hasProject
                            ? () => void runModuleAnalysis("reject")
                            : undefined
                        }
                        onClick={() => {
                          setView("all");
                          setFilter("reject");
                        }}
                      />
                    </div>
                  )}
                  <button
                    className="nav-sub nav-tree"
                    onClick={() => setSmartCategoryOpen((v) => !v)}
                  >
                    <CategoryNavIcon />
                    <b>智能分类</b>
                    <span className="fold">
                      {smartCategoryOpen ? <UpBoldIcon /> : <DownBoldIcon />}
                    </span>
                    <em>
                      {categoryCounts
                        .reduce((sum, c) => sum + c.count, 0)
                        .toLocaleString()}
                    </em>
                  </button>
                  {smartCategoryOpen && (
                    <div className="nav-children">
                      {(!hasProject ||
                        categoryCounts.every((c) => c.count === 0)) && (
                        <div className="nav-empty">识别中 / 暂无分类</div>
                      )}
                      {categoryCounts
                        .filter((c) => c.count > 0)
                        .map(({ category, count }) => {
                          const key = `cat:${category}` as const;
                          return (
                            <NavItem
                              key={category}
                              color={CATEGORY_COLOR[category]}
                              label={category}
                              count={count}
                              active={view === "all" && filter === key}
                              analyzing={reanalyzingKey === key}
                              onAnalyze={() => void runModuleAnalysis(key)}
                              onClick={() => {
                                setView("all");
                                setFilter(key);
                              }}
                            />
                          );
                        })}
                    </div>
                  )}
                  {SHOW_PROBLEM_NAV && (
                    <>
                      <button
                        className="nav-sub nav-tree"
                        onClick={() => setProblemNavOpen((v) => !v)}
                      >
                        <ProblemNavIcon />
                        <b>问题照片</b>
                        <span className="fold">
                          {problemNavOpen ? <UpBoldIcon /> : <DownBoldIcon />}
                        </span>
                        <em>
                          {problemCounts
                            .reduce((sum, p) => sum + p.count, 0)
                            .toLocaleString()}
                        </em>
                      </button>
                      {problemNavOpen && (
                        <div className="nav-children">
                          {(!hasProject ||
                            problemCounts.every((p) => p.count === 0)) && (
                            <div className="nav-empty">
                              重析后动态展示问题类型
                            </div>
                          )}
                          {problemCounts
                            .filter((p) => p.count > 0)
                            .map((p) => {
                              const key = `q:${p.key}` as const;
                              return (
                                <NavItem
                                  key={p.key}
                                  color={p.color}
                                  label={p.label}
                                  count={p.count}
                                  active={view === "all" && filter === key}
                                  analyzing={reanalyzingKey === key}
                                  onAnalyze={() => void runModuleAnalysis(key)}
                                  onClick={() => {
                                    setView("all");
                                    setFilter(key);
                                  }}
                                />
                              );
                            })}
                        </div>
                      )}
                    </>
                  )}
                  <NavItem
                    color="#6ec0b0"
                    label="相似重复"
                    count={cluster?.groups}
                    active={view === "groups"}
                    analyzing={reanalyzingKey === "groups"}
                    onAnalyze={
                      hasProject
                        ? () => void runModuleAnalysis("groups", true)
                        : undefined
                    }
                    onClick={openGroups}
                  />
                </>
              )}
              <div className="nav-spacer" />
            </>
          )}
        </nav>
      )}
    </>
  );
}
